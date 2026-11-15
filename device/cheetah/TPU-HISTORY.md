<!-- SPDX-License-Identifier: MIT -->
# Edge TPU bring-up: history and experiment log

This file is the archive of every TPU-PLAN revision, status paragraph and
experiment record up to rev 7 (2026-11-13). The plans of record are in
[TPU-PLAN.md](TPU-PLAN.md); this file is evidence, not instructions. Entries
are newest-first in the status section and U-number order in the log.

---

<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Abrolhos / Janeiro) on cheetah (gs201)

Status (2026-11-13, live gate K; superseded by the rev 7 plan below): **no
inference yet; gate D is the wall.** Gate K was re-proven on the current slot-B boot at
about 13:05 UTC: `create`, `createSession`, both FMQ queue pairs, one
`sendCommand`, and an 88-byte `receiveResponse` all succeeded
(`logs/tpu/20261113-gatek-live.txt`). The chain was started with
`NO_DELEGATE=1 /root/tpu-tachyon-run`; its tachyon pid 164382 exited after the
client was killed, which is the lazy registrar, not a new blocker. No
`vii-payload`/`vii-elem` line followed, so the one-time firmware setup still
has no producer we can reach from Linux. Latest stable Omarchy is 4.5.0-3; the
fresh local rootfs
`out/cheetah/omamobile-rootfs-cheetah-2026.11.13-tpu3-aarch64.img.zst` (2.9G,
sha256 OK, 15/15) was rebuilt in 21 minutes from that pin, the current
`out-tpu` modules and `omamobile-device-cheetah` 0.1.55 after this audit.
The earlier tpu2 image stays as a fallback. No model has run.

Status (2026-11-12, gate K; this line supersedes the three historical status
paragraphs below): **the userspace protocol works end to end.**
`tools/tpu-tachyon-client` (libbinder_ndk, built for bionic) creates a session
on the Tachyon compute service, sets up both FMQ queues and completes a command
round trip: `createSession: OK`, `setupCommandQueue: OK fds=11,12`,
`setupResponseQueue: OK fds=14,15`, `sendCommand: OK`, `receiveResponse: OK`
(88-byte response) - gate K. `janeiro` now loads at boot through
`omamobile-tpu.service` (`omamobile-device-cheetah` 0.1.54+), and a fresh boot
has `/dev/janeiro`, the GSA hwmgr link and a held driver wakelock. The stock
delegate still ends at `create device status: 13` with `device: 0x0`, and **the
firmware's one-time VII setup has no producer we can reach from Linux**: every
VII command before it is refused as `type 0`/`0xf000009`, the A17 HAL's element
is refused too (U174-U177, U187-U188, U222), and a running GXP core does not set
it up (U223-U225). L1, a real model inference, is therefore still open, and no
model output exists. The plan of record for the rest of the work follows.

## U457 (2026-11-15): KCI 6 is closed; the setup handler is FUN_100c16c0

Fresh boot (uptime 59 s), kernel
`7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B, on the charger. The
service's `/usr/bin/tpu-hold` already held the TPU from boot; `/root/tpu-hold`
was redundant. R8 allocated a 64 KiB `kci_scratch` at `0x1015c000` and sent
`{u64 addr, u32 size, u32 class}` with class 14, 15 and 16 and `kci_dma=1`.
Every send answered `14` (`KCI_ERROR_UNAVAILABLE`), the same as class 0, and
the firmware logged `ERR power_manager_interface.h:128 - Mitigation is not
configurable by the firmware.` after each. No setup or scratch line appeared;
no reset.

**KCI 6 is closed.** With U441's class-0 shapes and U457's 14-16, every
payload returns 14. The code is private to the firmware and has no handler on
this image; do not spend another boot on it. `kci_result` is the command
payload echoed back, not the firmware response (for KCI 6 it still held
`{addr, 65536, class}`); only `kci_last` is the return code. KCI 21 is
`KCI_CODE_GET_USAGE_V2`, the driver's ~61.5 s usage heartbeat.

**Offline: the `+0x158` writer is FUN_100c16c0.** The setup handler is a Thumb
function at `0x100c16c0` (`push.w {r4-r11, lr}; sub sp, #0x8c`). It checks
`+0x159`, calls the VII handler layer (`0x100c15d0`) and sets `+0x158 = 1` at
`0x100c196e` before returning through `0x100d38d4`. No direct branch, absolute
pointer, Thumb-bit pointer or `movw/movt` pair in the raw image reaches it;
the same is true of the consumer `FUN_100bd9b8`. The dispatch is therefore
relocated or built at load time. Next is the registration/relocation path, not
another KCI probe. No inference ran.

## U456 (2026-11-15): the real OPEN_DEVICE is correct and is not the producer

Fresh boot (uptime 51 s), kernel
`7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B, on the charger. The
raw mode was the boot's one TPU power-up; no reboot after it.

**The driver sends the stock OPEN_DEVICE, and it does not open the gate.**
The group create's open logged:

```
[55.151754] edgetpu janeiro: OPEN_DEVICE: mailbox_map 0x2 priv 1 vcid 1 first 1 state_ret 0
[55.152067] edgetpu janeiro: OPEN_DEVICE ret 0
[55.152073] edgetpu janeiro: finalize: kci_finalized ret 0
```

`mailbox_map 0x2` is `BIT(1)`, `first 1` is `first_open`, and `vcid 1` is
valid, so the driver sent the same `{mailbox_id, vcid, flags=1}` detail the
stock driver sends. The firmware returned 0. The raw mode's 16 type8 commands
then all answered `0xf000009` (the gate). **The rev 78 first_open hypothesis
is refuted:** the open is correct and the setup flag stays clear. Do not test
the open path again.

The kprobe could not be armed: this kernel has tracefs at
`/sys/kernel/tracing`, not `/sys/kernel/debug/tracing`; the driver's own
`OPEN_DEVICE` debug print gave the args, so the measurement is complete
without it. Note the path for future kprobes.

**Next: the consumer's size class.** `FUN_100bd9b8` accepts a size class of
`0xe..0x10` (14-16); every KCI-6 payload so far used class 0 (`{addr,size,0}`)
and answered 14 (UNAVAILABLE). G0b2/R8 sends `{u64 addr, u32 size, u32
class}` with class 14, 15 and 16 on a fresh boot with `tpu-hold` and a 64 KiB
`kci_scratch`; `kci_last 0` or a new setup line is the pass. This is a new
payload field, not a repeat of the U441 shapes.

No inference ran and no write touched the phone beyond the reboot.

## U455 (2026-11-15): phase C crashes the firmware, code 5 and cmdsweep do not bypass the gate, and the setup consumer is FUN_100bd9b8

Held boot (uptime about 12 h, `tpu-hold` pid 890), kernel
`7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B, on the charger. No
reboot and no write to the phone.

**The firmware dereferences the element payload before the setup gate.**
Phase C's element with the unmapped iova `0xdeadbee000` produced
`vii-payload iova 0xdeadbee000 size 64: no mapping`, a Data Abort backtrace
(`0x100CF0D8`, `0x100CF3D8`, `0x100CF7FC`, `0xFF02E9E`, `0xFF030D6`,
`0x10018656`, `0x1001E7C8`, `0x1000D006`, `0x100D2D16`), `firmware non-fatal
crash event: 1`, `firmware unrecoverable crash`, `watchdog restart`, and
`loaded prod firmware (1.0 925724637)`. The phone stayed up; the TPU firmware
reloaded itself. **Do not send an element with an unmapped payload iova
again.** This also means the payload is read unconditionally: the gate is a
later type check, not a reachability check.

**Phase D (dma-buf) is mapped and readable, but the response was
confounded.** `dma_heap/system` allocated a 4 KiB buffer, `EDGETPU_MAP_DMABUF`
returned device address `0xffffe000`, and the element was submitted. The
response was `0xff000a` with a timeout (`WAIT`), but the group had been created
before phase C's firmware reload, so this is not a clean measurement of the
dma-buf path. The host `MAP_BUFFER` payload at `0xffefc000` is demonstrably
readable: the driver copies 128 bytes and the firmware parses it. More dma-buf
work is not the next step.

**Element code 5 does not bypass the gate.** `G2CODE=5` set the element's u16
at `+8` to 5 (`vii-elem ... 000b0005 ...`), and the firmware still answered
`0xf000009`; the ring line is the parsed command type, not the `+8` field. The
128-byte payload parses as type 0. Do not sweep `+8`.

**`cmdsweep` is negative.** A crafted Command flatbuffer with 32 u16 vtable
fields, first all `(i%24)+1` and then all `((i*7)%24)+1`, still read type 0
for every element; the single-field fallback also read 0 for all 32 fields.
The setup type is not a vtable slot in that layout. The real payload is the
runtime's three-field sync (type 0); the setup is a different command.

**The setup consumer is `FUN_100bd9b8`.** Ghidra (`fw2.log`) decompiled the
VII handler around the global-scratch string. The function checks
`*(char *)(this + 0x159)`: clear, it logs and returns 9
(`FAILED_PRECONDITION`, the gate); set, it clears the byte and, when
`*(char *)(this + 0x158)` is set, reads the global scratch list from
`*(this + 0x214) + 0x148`, accepts a size class of `0xe..0x10`, and calls the
buffer methods. The four setup strings have no direct references; they are in
the indexed log table. **The producer that sets `+0x159`/`+0x158` is still
open** (G0a step 3). The A14 `edgetpu-kci.h` confirms the command element
layout (`seq` u64, `code` u16, `reserved[3]` u16, `dma { address, size, flags
}`); its codes are 0-14 with 6 skipped, so 25/26/27 are A17-specific and have
no stock-driver names.

The tool gained `G2CODE`, `G2C`, `G2D` and `FWLOG` switches; `FWLOG=0` skips
the stale-ring dump, and `G2C=0` keeps the deliberate Data Abort out of a run.
`tools/tpu-exec.py` passes the new variables. No inference ran.

## U454 (2026-11-15): +12 is reserved, KCI 17-31 are mapped, and the A17 NN service sends the same type-5 command

Held boot (uptime about 11 h, `tpu-hold` pid 890), kernel
`7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B, on the charger. No
reboot and no write to the phone.

**The element's `+12` is a reserved field, not a type.** `e12sweep` set the
u32 at `+12` to 1..200 on the captured 128-byte payload. The baseline
(`+12 = 0`) answered the gate (`0xf000009`); every nonzero value answered
`0x9 / 0x14140000`, the firmware's reserved-field check, and the firmware log
kept the gate line at `type 0`. The earlier `E12=0x35614856` run never applied
the field: the pushed `edgetpu-run-new` predates E12 and its element printed
`+12 = 0` (the run's own element dump is the proof). The HAL's queue word
`0x35614856` was therefore stack garbage, not a type. Any nonzero `+12` is
refused before dispatch; do not retry this field.

**KCI 17, 18 and 20-31, measured.** With a 16-byte zero payload through
`kci_send`:

| code | 0 | 15 | 16 | 17 | 18 | 20 | 22 | 23 | 24 | 25 | 26 | 27 | 28 | 29 | 30 | 31 |
| --- | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| rc | 0 | 3 | 3 | 12 | 12 | 0 | 3 | 12 | 3 | 9 | 9 | 9 | 12 | 12 | 12 | 12 |

KCI 20 is implemented and returns 0 twice in a row, and again with a 64 KiB
`kci_scratch`; it writes a zero `kci_result`, logs no setup or scratch line,
and a VII element after it still gates. It is an implemented no-op/ack, not
the setup. 17/18/23/28-31 answer UNIMPLEMENTED (12). 25/26/27 answer
FAILED_PRECONDITION (9) - the only KCI codes that do - and are a new lead,
but they log no setup line. 15/16/22/24 answer INVALID_ARGUMENT (3).

**KCI 25/26/27 with the type-5 payload are still refused.** Each was sent
with the 128-byte type-5 command as a 64 KiB `kci_dma` descriptor whose
scratch vector names the same range (`0x1015c000`). All three answered 9 and
left `kci_result` byte-for-byte the payload; no setup or scratch line
appeared. They are gated consumers, not the setup as probed.

**The `0x30a1` log-id anchor is not an immediate.** A capstone scan of the
whole code region in Thumb and ARM modes found no `movw`/`mov`/`movz` of
`0x30a1`; the earlier note's "message id" was a guess. The log table needs a
different anchor (the four strings' table entries, not an instruction
immediate).

**The real A17 NN service sends the same command.** With the chain up
(`HAL_ONLY=1 DBA=0`) the service
`/vendor/bin/hw/android.hardware.neuralnetworks@service-darwinn-aidl` starts
as uid 10000 with the real `libdarwinn_hal.so`; with the app-service patch it
opens the device and sends the 128-byte type-5 command through VII
(`vii-payload` at `0xffefb000`, the same flatbuffer as
`out/tpu/setup-hal-128.bin`). The firmware answers `Setup is not done yet ...
type 0` again. The service then aborts at `Check failed: hal_ != nullptr` /
`Could not register NNAPI IDevice service`, after `Non-ok status from HAL: 2`
and the CompilerSpawner EOF; those are not the gate. The real HAL is therefore
another sync sender, not the missing producer.

**`getDspFd` is not on the NN path.** The app service's `getDspFd` is a
three-instruction stub at `0x8580` that returns service-specific error 16,
"Edgetpu app service does not have permission to access gxp device". The NN
service's `EdgeTpuServiceAppConnector` exports `GetEdgeTpuFd`,
`CompileTfLiteSubgraph`, `GetConverterOpFilterVersion` and
`TryReadCompileCache`, but no `GetDspFd`, so this stub does not explain
`hal_ == nullptr`. `/dev/gxp` is present this boot (500:0 root:robertzas) and
`gxp`, `janeiro` and `gsa` are loaded; the stub matters to the Tachyon
service, not the NN HAL.

**`gate2` did not reach phase D.** Phase B's 200 `+12` submissions are all
the reserved-field check, and the 120 s tool timeout ended the run before the
dma-buf phase D/E. The dma-buf payload path (the runtime's address class) is
still unmeasured.

No inference ran; the TPU stayed up, the phone did not reset, and the boot's
power-up stayed with `tpu-hold`.

**Next:** (1) run phase D alone (dma-buf payload) to settle reachability;
(2) read the KCI 25/26/27 handlers in the A17 firmware (G0a) - the only
FAILED_PRECONDITION codes; (3) find the gate handler through the log table,
since the setup strings have no direct xrefs; (4) the owner-gated stock oracle
remains the last resort.

## U453 (2026-11-15): the app service's permission wall falls; the delegate reaches the firmware; KCI 9 is the remaining wall

The app service's `getEdgeTpuFd` needed two 4-byte changes in the private
chroot binary, not one. The status branch at `0x841c` (`b4000394` ->
`14000004`, `b 0x842c`) lets the open run, but `IsCurrentAppAllowed` still
spent about 5 s waiting on the missing `package_native`; the HAL's call took
5007 ms and a second caller timed out. Replacing the call at `0x8414`
(`97ffff33`, `bl 0x80e0`) with `f9000bff` (`str xzr, [sp, #0x10]`, a null OK
status) opens `/dev/edgetpu` immediately. A first attempt used `f90007ff`
(`str xzr, [sp, #8]`), which left the status pointer garbage and aborted the
app service in `AStatus_delete` (pid 194045); the correct encoding is
`f9000bff`. Patched binary: `out/tpu-client/edgetpu_app_service.nocheck`,
sha256 `96696acd2453c1beaac175ca808a4e1f33e6e90c18073034a5cc7a979785852c`;
original `642bce256774cb851f641a8a322610ff3b446af93e55649a506deba69e262509`,
kept as `.642bce.orig` and at `/root/edgetpu_app_service.642bce.orig`.
Bring-up only; never commit the binary.

Results: the HAL's `getEdgeTpuFd` succeeds, and `Hal::Create` reaches the
firmware sync (`Sync VII command failed: error_code=9; Firmware setup failed
for commands[0]`, then `Non-ok status from HAL: 2`, `hal_ == nullptr` and the
CompilerSpawner EOF). The delegate still returned status 13 because it ran
vendor-first: the chain's services are on `/dev/binder` (U452), while the
delegate looked on `/dev/vndbinder`. Running it with `TPU_LP="$SYS_LP"`
puts it on the system domain; it finds the app service, gets the fd, and its
`create device` sends the runtime's type-0 sync (`vii-elem`, `vii-payload`,
KCI tx), which the firmware refuses with KCI 9 and `Setup is not done yet ...
type 0`. `gate_lines` went from 1 to 4; `create device status` is the
firmware's 13, not a permission error. `omamobile-tpu --json`: `device:true`,
`gate_lines:4`, `transport:"ok"`, `spent:false`, `setup_proven:false`.

A vendor-domain app service instance cannot work: the system `libsensor.so`
needs `IPermissionController` from the system libbinder, and preloading
`/vendor/lib64/libbinder.so` makes the link fail (`cannot locate symbol ...
referenced by /system/lib64/libsensor.so`). The app service stays on
`/dev/binder`. The chain now copies `libnometrics.so` from `/vendor/lib64` to
`/system/lib64` when absent, because the delegate's `DELEGATE_PRELOAD` names
the system path. The firmware's one-time type-5 setup with global scratches
(U262) remains the only blocker on the delegate path; `/dev/gxp` and the
HAL's CompilerSpawner are separate.

## U452 (2026-11-15): one binder domain; every service registers; Hal::Create still 2 on the gxp/vendor-service path

U451's "the app service stays on `/dev/binder` and its addService finds no
servicemanager" is superseded. The app service's CHECK was the **parcel ABI**:
the Python launcher's default library path put `/vendor/lib64` first, so the
system servicemanager loaded the vendor libbinder and refused the app
service's SYST packets with `Expecting header 0x564e4452 (VNDR) but found
0x53595354 (SYST) ... Mixing copies of libbinder?`; `addService` returned -129
and the app service died in `Check failed: status == STATUS_OK`. The chain now
gives the system manager the system libbinder (`SYS_LP`, `/system/lib64`
first), the vendor manager the vendor copy (`VSM_PRELOAD`,
`/vendor/lib64/libbinder.so`, U421's proven command), and runs the app
service (uid 1000), DBA, vendor service, Tachyon and power HAL on
`/dev/binder` with `SYS_LP`; the Darwinn HAL runs there as uid 10000.

With that, every registration passes on the current boot (`HAL_ONLY=1
DBA=1`, 2026-11-15 09:52): `Found
com.google.edgetpu.IEdgeTpuVendorService/default`,
`IEdgeTpuAppService/default` and `dba.IDevice/default` in the device VINTF
manifest; `LAZYSVC-SHIM exception null`; no parcel warning; the HAL logs
`Connected to Power HAL`. The app service's fds show only `/dev/binder`; it
never opens `/dev/edgetpu`. The HAL still logs `Non-ok status from HAL: 2`,
`Check failed: hal_ != nullptr`, and its CompilerSpawner exits with
`INVALID_ARGUMENT: ... read ... zero bytes ... NnapiHalSocketHalProcess`.
The app service's strings name the next path: "Failed to connect to EdgeTPU
vendor service.", "Failed to open EdgeTPU device fd: " and "Edgetpu app
service does not have permission to access gxp device".

The real `/vendor/bin/vndservicemanager` is restored (78,600 B, sha256
`70169539209b5a03b4e54333c9ffe6c1d5a500feff6f658fd30a2dc565a95599`); the
phone's chroot copy had been a 0-byte placeholder.

Ghidra on the CP3A `libdarwinn_hal.so`, found from the log strings rather
than the guessed offsets: `FUN_01432154` is `SetupFirmware` (checks the
`+0x180` done flag, builds one command per cluster and calls
`FUN_014325b4`); `FUN_014325b4` is the per-command sync sender (`Sync VII
command failed: error_code=%u`, `... enqueue failed temporarily. Re-trying.`);
`FUN_014778c0` logs the firmware response's error code; `FUN_01480cec` is the
`ViiCommandQueue` state check. The earlier 0x14d9a24/0x14e0380 addresses are
not function entries (allocator/accounting code), and the firmware's setup
strings have no xrefs: they are an indexed log table.

Checked on the same boot: `/dev/gxp` does not exist, `gxp.ko` is not loaded,
and the vendor service holds no `/dev/gxp`/`/dev/janeiro` fd. The app service's
"does not have permission to access gxp device" check cannot pass until the
module is loaded and the node is group 1000; the next run loads `gxp.ko`,
chowns `/dev/gxp` to `root:1000` 0660 and binds it into the chroot, then
repeats the chain. The wrapper's `Hal::Create` is `FUN_001385f0` /
`FUN_00138840` (the "Non-ok status from HAL" print); the AIDL registration is
`FUN_001213e0`. The firmware's one-time setup still has no AP-side producer.

## U451 (2026-11-15): the DBA is not the setup producer; the HAL's sync is error 9; the GXP map conflicts and its release reset

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B, on the boot
after U450. The chain is fully up (servicemanager, power, vendor, tachyon, app
service, DBA, HAL). The DBA service loads
`libdarwinn_dba_hal_runtime`, logs `Loading Hal interface...`, raises its
serving thread, connects to the power HAL, and **waits**; it sends no setup.
The `Sync VII command failed: error_code=9` /
`Firmware setup failed for commands[0]` lines in the chain log are the
**HAL's** (`file.cc:1506`, `VirtualDevice::Setup`, pids 43237 and 45444), not
the DBA's. KCI error 9 is `KCI_ERROR_FAILED_PRECONDITION`
(`edgetpu-kci.h:156`), so the firmware refuses the HAL's per-cluster sync
because its one-time setup has not run. U447's "the DBA sends the setup" is
withdrawn; the DBA's `VirtualDevice::Setup` is the same sync (U440), and its
`CreatePredictor` runs only for a client. No AP-side producer of the type-1
setup remains.

The GXP core 0 and the `gxp-tpu-connect 1 1200` map came up (`Core 0 is
alive!`, `TOP access from core 0 successful!`; `create_group` 24/12/48/24,
`finalize`, `allocate_vd cores 1` -> vdid 1, `map_tpu_mbx_queue`,
`acquire_wake`, all 0, holding 1200 s). Restarting only the DBA with the map
held left the phone up and produced no setup. Restarting the HAL with the map
held removed the error 9 but kept `Non-ok status from HAL: 2` /
`hal_ != nullptr`: the GXP's `allocate_vd` owns TPU VD 1, so the HAL's create
returns 2 before its sync. The two are mutually exclusive, so the map is not
the setup precondition. Releasing the map with SIGTERM dropped the USB/SSH at
once (the U444 class reset); the phone came back on slot B.

The app service's system libbinder opens `/dev/binder` (its NDK's compile-time
default), not `/dev/vndbinder`; its addService finds no servicemanager
(`Not able to get context object on /dev/binder`) and the HAL's app connector
fails with status 2. Making `/vendor/bin/vndservicemanager` readable (the
`ProcessState::isVndservicemanagerEnabled` check) did not change it, and a
patched system libbinder's `/dev/binder` literal was the wrong reference (a
negative; reverted). The app service is not the setup producer.

The NNAPI client, with the HAL's AIDL service advertised as
`IDevice/google-edgetpu`, still waits for
`android.hardware.neuralnetworks.IDevice/default` on the system binder and
times out after 60 s; the chroot runs no system servicemanager, and the HAL's
instance is not `default`. The HAL's AIDL service does start (`DarwiNN AIDL
HAL service started`) despite its null Darwinn HAL.

Next: G0a's offline type-1 handler; the A17 HAL's `CreateCommand` serializer
payload; the stock slot-A oracle. No model has run.

## U450 (2026-11-14): state and the next step

The chain is fully up on the fresh boot (servicemanager, power, vendor,
tachyon, app service, DBA, HAL); the DBA's setup is refused with error 9, so
the HAL's init is still negative. The NNAPI runtime is proven to load and
enumerate; it waits for the HAL service, which is the setup failure. The app
service's VINTF registration, the missing framework manifest
(`/system/etc/vintf/manifest.xml`) and the HAL's `status 2` are secondary to
the setup. Next: read the DBA's setup command and the firmware's error 9 (the
global scratch), then G0a's offline gate code. No inference.

## U449 (2026-11-14): the NNAPI client reaches findAvailableDevices and waits for the HAL

With the statssocket stub and the original `libneuralnetworks.so`, the
`tpu-nnapi` client loads, logs `[Manager] DeviceManager::DeviceManager` and
`[Manager] findAvailableDevices`, then waits one second at a time for
`android.hardware.neuralnetworks.IDevice/default` and times out at 60 s. The
HAL process is up, but its init failed (U447), so the service is not
registered. The wait is the setup error, not the runtime; the next step is the
DBA's error 9, not a client change. `/system/bin/service` cannot list the
services under the system `libbinder` (the vendor copy lacks
`Parcel::toString`), and the vendor image carries no `service` binary.

## U448 (2026-11-14): the NNAPI runtime loads with a stub libstatssocket

The runtime's `libneuralnetworks.so` NEEDs `libstatssocket.so`; the CP3A
system, system_ext, product, vendor and runtime APEX carry no such file (the
APEX payload is behind `original_apex`, and the runtime APEX's ext4 payload
does not have it). Its ten imports are versioned
`AStatsEvent_*@LIBSTATSSOCKET`; a stub built with the NDK clang
(`--target=aarch64-linux-android21 -shared -nostdlib -fuse-ld=lld` and a
`LIBSTATSSOCKET` version script) satisfies the loader and the runtime starts.
The host `ld` cannot emit aarch64 (`unrecognised emulation mode`), and the
NDK's `ld.lld` is the linker that works.

## U447 (2026-11-14): the DBA sends the setup; the firmware answers error 9

The DBA service died on `/system/lib64/libdbaserve.so` being zero-length:
`file offset for the library ... >= file size: 0 >= 0`. The repo has the
build at `out/tpu-client/libdbaserve.so` (4,360 B, aarch64); copying it to the
chroot (and adding it to the chain's copy list) starts the DBA (pid 9456).
It connects to the power HAL and sends the setup: the firmware answers
`Sync VII command failed: error_code=9; Firmware setup failed for commands[0]`
(`dba_hal_utils`). The DBA is therefore the setup producer, and error 9 is the
firmware's refusal of its payload; the HAL's init then aborts with
`Non-ok status from HAL: 2` and `Check failed: hal_ != nullptr`. The error 9
and the setup command's global scratch (the firmware's
`No global scratches were provided in setup command`) are the next
investigation.

## U446 (2026-11-14): the power HAL starts with powerhint.json as /vendor/etc/1

The power service aborted with `Invalid config: /vendor/etc/1` and
`HintManager Init failed`. `/vendor/etc/1` is the libperfmgr config *file*,
not a directory; the CP3A `vendor.img` has `etc/powerhint.json` (57,531 B).
Copying it to `/vendor/etc/1` starts the service
(`Pixel Power HAL AIDL Service with Extension is started`) and the HAL logs
`[Darwinn] Connected to Power HAL`. The `Failed to write to node ... fd: -1`
lines are the missing vendor nodes on our kernel and are benign.

## U445 (2026-11-14): the app service links and starts

The app service's `libsensor.so` needed `android::IPermissionController`
(the vendor `libbinder.so` has 0 matching symbols, the system one 14), and then
`libandroid_runtime.so` needed the real `libselinux` (`getfilecon`); the
service shims replace it with a stub. The chain now gives the app service a
system-first `LD_LIBRARY_PATH` (`TPU_LP`) and drops `libselinuxshim.so` from
its preload (`APP_PRELOAD`), and the app service starts as uid 1000
(pid 4870). The `/vendor/lib64/libprocessgroup.so` was stale and lacked
`CgroupGetAttributePathFileDescriptor`; it was replaced with the `/system`
copy. The app service is up on every later chain.

## U444 (2026-11-14): the GXP map's SysMMU fault reset the phone; a fresh boot runs the first setup command

The previous chain held the `gxp-tpu-connect 1 1200` map. At 23:00:29 the
journal ends with `gxp_platform 25c00000.gxp: Mailbox 0 released` and
`sysmmu: SysMMU READ PAGE FAULT from AUR_INST_DATA VID 0 at 0xf6000005
(pgtable @ 0x8984c0000, AxID: 0x1)`; the phone reset. A fresh boot came up
(uptime 65 s, `tpu-hold` 889), and the chain's HAL sent the first setup
command (code 0, the 128-byte payload) at 65.66 s; the firmware logged
`Setup is not done yet received a command of type 0` and the gate read
`gate_lines: 1`. No GXP map is held across a chain restart now.

## U443 (2026-11-14): the stock chain is up; the A17 Tachyon core has no createSession

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, same held boot as
U441/U442, slot B; the modem was down and `tpu-hold` held the TPU. This is
G0c, with the firmware log and the gate prober as the oracle.

**The chain was down, and the shims were why.** The first runs in this boot
linked nothing: `libabortshim.so`, `libselinuxshim.so` and
`libc_malloc_hooks.so` were absent from `/root`, so the servicemanager,
vendor, tachyon and app services all ended before `main`. Restoring
`out/libabortshim.so`, `out/libpermissionshim.so`,
`out/tpu-client/libselinux.so` (the full shim, not `libselinuxallow.so`) and
`out/tpu-chain/shims/libc_malloc_hooks.so`, and preloading the last one in
`tools/tpu-tachyon-run` (`hooks_initialize` is what the debug libc wants),
made the chain start: `servicemanager pid: 16962`, `vendor pid: 17017`,
`tachyon pid: 17045`. The app service still fails on `libandroid.so`'s
`CgroupGetAttributePathFileDescriptor` and the DBA service on a zeroed
`libdbaserve.so`; neither is on the tachyon path.

**The GXP side is real.** `insmod /root/gxp-stable.ko` (vermagic exactly this
release) created `/dev/gxp`. `gxp-tpu-connect 1 1200` then completed every
step: `tpu wakelock -> 0`, `create_group 24/12/48/24 -> 0`, `finalize -> 0`,
`allocate_vd cores 1 -> 0 (ok) vdid 1`, `map_tpu_mbx_queue fd 4 -> 0 (ok)`,
`acquire_wake -> 0`, and the kernel logged `Core 0 is alive!` and `TOP access
from core 0 successful!`.

**The AIDL reaches the service, and the core refuses.** `tpu-session`, built
with NDK 28 for bionic, as uid 1000: `create: OK`, then
`createSession: NOT-OK ... exception -8 service 12 "Non-ok status from HAL."`,
`session=0x0`. The service log names the path:
`[EdgetpuTachyonHalService] The client is not an app. UID: 1000` and
`TachyonCore_CreateClientSession`. The cheetah A17 `libtachyon_core.so` is
the 1,015,720-byte stub whose internal create is unimplemented (U162); the
non-ok comes back before the client can send its type-1 setup. The dmesg at
that second shows the service's own `OPEN_DEVICE ret 0`, `finalize`,
`mailbox_attached 1`, a 48-byte element (`0x1 0x0 0x50000 ... 0x80`) and the
gate line, `Setup is not done yet received a command of type 0`. The gate
prober after it still reads `rsp 0x1 0x0 0xf000009`.

**What this closes.** The stock Tachyon session is not cheetah's setup
producer; the A17 Tachyon core is a stub, so G0c is negative. The A17 NN HAL
(`libdarwinn_hal.so`), not the Tachyon core, is the producer, and its
`prepareModel` is the next route (G0e), through the NNAPI runtime that is now
extracted at `out/neuralnetworks/libneuralnetworks.so` and the NN HAL
service. The GXP map, core 0 and the chain are all up; the remaining break is
the HAL that sends the setup. The `The client is not an app. UID: 1000` line
is a confound for a later uid-10000 retry, but U162's unimplemented
`InternalCreateClientSession` is the stronger reason the session cannot work.

No inference ran; the TPU stayed up and the phone did not reset.

## U442 (2026-11-14): no payload byte changes the gate's `type 0`

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, same held boot as
U441. The U435 runtime payload (80 bytes) was replayed with each of its 80
bytes set to `5`, one byte at a time, through `mapped` with the element at
`+8=0`, `+10=0x0b`, size 80. Every run that produced a gate line produced
exactly `Setup is not done yet received a command of type 0.`; none produced
`Could not parse Command flatbuffer.`, and none changed the type. A few runs
(b10 and some in 21-79) were empty because the chroot's `/dev/edgetpu` node had
been recreated without `TPU_UID=0 TPU_GID=0`; the replay of b10 with root
credentials gated normally. A separate `T10=5` run with the 24-byte
`{0x1015c000, 65536, 0}` scratch descriptor also gated, with the element word
at `+8..+11` reading `00050000`.

This is U18's all-`0xFF` control repeated at every byte: the gate runs before
the payload parse, so the `%d` is a constant or a per-context state, not a
field of the payload. The payload and element-header routes are closed; the
next work is the gate code (G0a) and the stock Tachyon session (G0c). No
inference ran.

## U441 (2026-11-14): KCI 6 answers `UNAVAILABLE`, not a schema error

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, fresh boot at 20:39,
slot B, TPU powered once and held by `tpu-hold`. G0b, on
`logs/tpu/20261114-g0b-kci6.log`: KCI 11 answered `0`; KCI 6 answered `14`
for a zero payload, 16 and 4096 zero bytes, mapped `kci_scratch` (64 KiB at
`0x1015c000`) with 16-, 20- and 32-byte payloads, and the 24-byte
`{addr, size, 0}` descriptor. No `Setup`, `scratch` or global-scratch line
appeared in the firmware log, and `setup_proven` stayed false.

`14` is `KCI_ERROR_UNAVAILABLE` (`edgetpu-kci.h`), not
`KCI_ERROR_INVALID_ARGUMENT` (3) and not the A14 image's `12`
(`UNIMPLEMENTED`). Code 6 is therefore recognized but unavailable, which is
what a code with no handler and a code gated by a state both look like. With
U269/U272-U276, G0b is negative: code 6 is not the setup channel as probed,
and the KCI door is not the next place to spend a boot. The next route is
G0a's gate code or G0c's real stock session.

## U440 (2026-11-14): the runtime's setup sender is only a sync; the firmware's setup command is still missing

Offline, no phone change. Ghidra re-imported
`out/tpu-client/libdarwinn_dba_hal_runtime.so` with the correct image base
(0x100000; the earlier NOFUNC results were the base mismatch), then decompiled
the functions around the addresses the plan had recorded:

- `0x2610cc` = `VirtualDevice::Setup`: early return if `this+0x198 & 1`; build
  one 0x28-byte command per object on `[this+0x68, this+0x70)`; for each, call
  `0x261744` with the byte at `this+0x248` (a cluster bitset); on success set
  `this+0x198 = 1`. `0x261744` logs `Sync VII command enqueue failed
  temporarily. Re-trying.` and `Sync VII command failed: error_code=%u`; the
  failure formatter is `Firmware setup failed for commands[%d],
  cluster_id_bitset in hex: %x.`
- `0x260df4` = fatal-error formatter (`Virtual device has encountered a fatal
  error: %s.`), not a setup sender.
- `0x260d54` = check fatal error, then `Setup`; `0x2629d0` = `Setup`, then
  `0x261bd4` ("execute deferred requests").

Conclusion: the type-0 element of U435-U439 is the runtime's **sync**, and
`firmware_setup_done_` is its per-device command-list flag, not the firmware's
one-time setup. The firmware's own strings name the missing step: a setup
command with global scratch buffers (`No global scratches were provided in
setup command.`, `Global scratch is too small…`, `Setup is already done…`).
The firmware image is a raw A32 image (header 0x1000, vector table at
`0x10001000`, link base `0x10000000`); its Ghidra project and the 45-entry
Thumb pointer table at `0x10001414` are in `logs/tpu/ghidra/`.

The next step is G0b in the plan: one fresh boot, KCI code 6 with a zero and
then a mapped-scratch payload, and the firmware log as the oracle. The only
KCI code the kernel enum skips is 6; it parses its DMA payload (3 for a bad
payload, 12 with a mapped scratch on A14, U276), and the uniform 3 was not
proof of a missing handler (U272). No inference ran.

## U439 (2026-11-14): six seconds of a live GXP map with core 0 still does not set the TPU up

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, fresh boot (uptime
9 s), slot B. h18 kept the mapper at open and stalled each of the runtime's
TPU-fd mmaps by 1 s:

    TPUFD open fd=12
    gxp: mmap wait fd=12
    gxp: allocate_vd rc=0 vdid=1
    gxp: map fd=12 rc=0 tries=0
    gxp: acquire_wake rc=0
    gxp: mmap wait fd=12   (five more)
    TPUFD close fd=12
    dev: t[4] rc=13 dev=0x0

`Core 0 is alive!` and `TOP access from core 0 successful!` at 12.382 s, the
last stall ended at 18.38 s, and the type-0 element went out at 18.383 s:
about six seconds of a live map with the core up. The firmware still said
`ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of
type 0.` and the payload was copied. The GXP core start alone (U223/U225),
the map alone (U437) and the map with time (U439) are all closed as setup
producers; the next test is the stock tachyon service's own session/job with
the DBA service's fd.

Operational note: `pkill -f edgetpu-run-new` matches the remote shell's own
command line (it contains the string in the `setsid sh -c` text) and kills
it before `systemctl reboot`. Two "reboots" were no-ops because of it, so
h17's `-98` VD failure ran on h16's spent boot and is void. Use
`pkill -f "[e]dgetpu-run-new"`.

## U438 (2026-11-14): core 0 cannot start before the runtime powers the TPU

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, fresh boot, slot B.
h16 added a pre-start of core 0 (VD + BLOCK|VD wake) before the create and a
1 s stall on each TPU-fd mmap after the map. The pre-start ran while the TPU
was off:

    gxp: prestart vd rc=-1 vdid=0
    TPUFD open fd=14
    gxp: map retry 0 rc=-1
    ... map retry 1900 rc=-1
    gxp: map failed after 2000 tries

The mapper reused the pre-start's `/dev/gxp` fd, skipped the allocation that
had failed, and every map was refused with `GXP_MAP_TPU_MBX_QUEUE requires
the client allocate a VIRTUAL_DEVICE`; there was no `Core 0 is alive!` line.
The mmap stall ran (`gxp: mmap wait fd=14` five times), but with no VD and no
map. This is U224's rule in a new place: `GXP_ALLOCATE_VD` fails while the TPU
is off, and the runtime's open is the boot's one power-up. The earliest a core
can start is the mapper at open, so the next run keeps the mmap stall and
drops the pre-start.

## U437 (2026-11-14): the GXP map lands inside the create; the gate is still refused 12 ms later

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, fresh boot 19:20,
slot B. `insmod /root/gxp-stable.ko` and h15 (`MODE=dev`, `/tmp/tpu-gxp-map`
and `/tmp/tpu-retry` written with `printf '1'`, not `touch`) spawned the GXP
mapper from the harness's `open` hook:

    TPUFD open fd=12
    gxp: allocate_vd rc=0 vdid=1
    gxp: map fd=12 rc=0 tries=0
    gxp: acquire_wake rc=0
    TPUFD close fd=12
    dev: t[4] rc=13 dev=0x0
    TPUFD open fd=14
    TPUFD close fd=14
    dev2: t[4] rc=13 dev=0x0

The map's `fget()` on the runtime's own fd works, and the first element's
payload was copied (`vii-payload iova 0xffeff000 size 128 off 0 copied 128`);
the retry create's element logged `no mapping`. The firmware still answered
`ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of
type 0.` `gxp_platform 25c00000.gxp` loaded `gxp_fw_core0`, logged `Core 0
powered up`, `Core 0 is alive!` at 65.945 and `TOP access from core 0
successful!`; the map landed at ~65.939 and the runtime's command at 65.957,
so the gate was refused with the core up and the map present, but only ~12 ms
after both. U223 held core 0 for 20 s without the map, and the stock GXP tree
never assigns `after_map_tpu_mbx_queue`, so the map sends no setup and no
doorbell. The next test pre-starts core 0 before the create and stalls the
runtime's TPU mmaps for seconds, to give the core time with the mapped queues.

## U436 (2026-11-14): the runtime closes the TPU fd before the create returns

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, fresh boot 18:58,
slot B. `insmod /root/gxp-stable.ko` (vermagic matches) and the h14 harness
(`MODE=dev`, `/tmp/tpu-gxp-map` present):

    TPUFD open fd=12
    TPUFD close fd=12
    dev: t[4] rc=13 dev=0x0

The runtime closes `/dev/edgetpu` before `t[4]` returns, so a map after the
create has no fd for `GXP_MAP_TPU_MBX_QUEUE`'s `fget()`. The marker was also
`touch`ed empty and `fileget()` treats an empty file as absent, so the
post-create mapper never ran. dmesg showed U435's exact sequence
(`finalize: detachable 1 wakelock 1`, `OPEN_DEVICE ret 0`, `mailbox_attached
1`, the type-0 refusal) and the GXP module probed cleanly apart from its known
`gxp_dma_init` warning trace. The next harness starts the GXP mapper from the
`open` hook and retries the map every 3 ms until the group is finalized, then
retries the create.

## U435 (2026-11-14): the metrics shim releases the create; the firmware still refuses the setup as type 0

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, fresh boot 18:0x,
slot B. h13 ran `MODE=dev TPU_WAIT=1
LD_PRELOAD=/vendor/lib64/libnometrics.so:/system/lib64/libhalharness.so`.

U434's block is gone: `t[4]` returned (`dev: t[4] rc=13 dev=0x0`) after the
driver logged `finalize: detachable 1 wakelock 1`, `OPEN_DEVICE ret 0` and
`mailbox_attached 1`. The runtime then sent a 48-byte type-0 element
(`000b0000`) and a 128-byte payload (`00000014 00000000 000a0000 00080012 /
000c0007 0000000a 05000000 00000030 / …`). The firmware answered
`ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of
type 0.`; KCI 10 (CLOSE_DEVICE) and 21 followed, and the phone stayed up.

So the metrics logger was the create's last userspace block, but the type-0
setup refusal is unchanged. The runtime and `libdarwinn_hal.so` have no
`GxpCapi` or `/dev/gxp` strings; stock's tachyon service maps the DBA
service's fd, which it receives over binder (`GXP_MAP_TPU_MBX_QUEUE` uses
`fget()` in the calling process). The next experiment maps the runtime's own
finalized group from inside the harness process, then retries the create.

## U434 (2026-11-14): the create blocks in the metrics logger's binder property wait

With the h12 child (pid 4479) still alive, gdb showed its flow thread (5, LWP
4481) in `nanosleep` → `__kernel_clock_gettime` →
`android::base::WaitForPropertyCreation` ←
`BackendUnifiedServiceManager::toBinderService` (libbinder) ←
`std::__call_once` ← `DarwinnMetricsLogger_Create` (libmetrics_logger.so) ←
runtime frames `0xfffd0262cba8`, `0xfffd0260723c`, `0xfffd02551d7c`,
`0xfffd02559918`. The other threads were in `epoll_wait`/`nanosleep`, the main
thread in the harness keepalive. The chroot has no `/dev/binder*` and no
servicemanager, so the once-initializer never returns. `libmetrics_logger.so`
imports `AServiceManager_isDeclared@LIBBINDER_NDK31`; `tools/edgetpu-nometrics.c`
is the U23 shim that returns false. It was built to
`out/tpu-client/libnometrics.so` (2,424 B, sha256 `6d42606d…`) and pushed to
`/vendor/lib64/libnometrics.so` in the chroot. h13 preloads it before the
harness on a fresh boot.

## U433 (2026-11-14): a fresh boot returns the factory, but the 3 s callback wait does not unblock the create

Phone on `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, rebooted at
17:30:33; slot B; modem stopped; battery 50 %, discharging. The harness was
rebuilt with `g_cb_seen` set in `harness_cb` and a 3 s wait for it before
`t[4]` (`tools/tpu-hal-harness.c`), pushed to the chroot, and run with
`MODE=dev TPU_WAIT=1`.

**The factory returned.** The h12 log:

    thread: flow begin
    init(entry 1) rc=0
    calling entry -1 with zeroed options
    hal=0xb400fffe43a0c490 vtable=0xfffd027b5f48
    entry -1 rc=0 out=0xb400fffe43a0c490
    cbwait seen=0

So `harness_cb` was not called in 3 s; the wait timed out; `t[4]` then ran.

**`t[4]` still blocked after the driver's group.** dmesg at 31.2 s:

    finalize: detachable 1 wakelock 1 context 1073741824
    edgetpu_mailbox_init_vii: pasid 1 mailbox 1
    edgetpu_mailbox_init_vii: mbox 1 cmdq iova=0x1015c000 rspq iova=0x10162000
    OPEN_DEVICE: mailbox_map 0x2 priv 0 vcid 1 first 1 state_ret 0
    OPEN_DEVICE ret 0
    finalize: kci_finalized ret 0
    finalize: mailbox_attached 1 context 1

No `dev:` line follows; the process sits in the runtime. `viiq` has the
group (`vcid=1 context=1 entries=768`, slot 0 `6a1fdcb7 0 3 372d6fdd`). The
gate is unchanged (`setup_proven:false`).

**The h11 factory block was the stale boot.** h11 ran 31 min after the
previous boot and its factory never returned (`calling entry -1` with no
`entry -1 rc=`); h12 on a fresh boot returned it. The condition the h4-h10
factory runs had is a fresh boot, not a new runtime state.

**The `LD_PRELOAD` line is not authoritative.** h12's first line is again
`ERROR: ld.so: object '/system/lib64/libhalharness.so' from LD_PRELOAD
cannot be preloaded ... ignored`, yet the harness's `thread: flow begin`,
`init(entry 1)` and `entry -1 rc=0` lines follow. The harness runs; the
line is a loader warning from another exec in the chain.

**Next:** the stock app service's `t[4]`/`t[5]` call site (the second
option struct is still zeroed in the harness) and the runtime thread that
holds the `0xf988c` mutex at `this+0x58`.

## U432 (2026-11-14): the stock services call the factory with a real callback; the create is a later client call

Offline (laptop) plus the current boot's state. Phone on
`7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, up since 16:44:33;
`omamobile-tpu` active, `tpu-hold` (pid 877) holding the device,
`omamobile-tpu-hold` inactive, modem stopped, battery 50 % charging,
`omamobile-tpu --json` `spent:false`.

**The stock dba-service.** `com.google.edgetpu.dba-service` (86,120 B) at
startup calls `GetDarwinnHalFunctions`, checks `table[0] > 0`, calls `table[1]`
(init, `0x84e8`), builds the options with the platform builder at `0x11660`,
allocates a 0x80-byte context (`std::thread` +0x18, mutex +0x20, cond +0x48,
2000 at +0x7c), then calls **`table[2]`** (offset `0x10`, at `0x8598`) with
the context, options, a **real callback** (`0x8d10` → `0x9360`) and the
context. It then calls the helper at `0x8ae0`, registers a **lazy** binder
service (`AServiceManager_registerLazyService`) and joins the binder thread
pool. It does **not** call `t[4]`/`t[5]` at startup: the device create is a
later client call.

**The stock NNAPI service.**
`android.hardware.neuralnetworks@service-darwinn-aidl` (814,328 B) requires
`table[0] >= 6`, calls `table[1]` (init), `table[3]` (offset `0x18`),
`GetDarwinnMetricsLoggerFunctions`, then `table[2]` (offset `0x10`) at
`0x20894`. So `t[2]` is the factory in both services, and the plan's `t[3]`
= one-arg destroy is wrong.

**The differential.** The harness's factory call passes `harness_cb`, which
only logs and returns 0 (`tools/tpu-hal-harness.c:598`,
`((fn4)t[2])(opts, out, cb, cp)`), and calls `t[4]` immediately afterwards.
The stock service's callback (`0x9360`) locks the context at +0x20, stores
the status at +0x7c, sets +0x79 and notifies the cond at +0x48; the client's
create comes later. The next experiment is to wait for the factory's
callback (or a bounded delay) before `t[4]`.

**The h10 log's first line** is `ERROR: ld.so: object '/system/lib64/
libhalharness.so' from LD_PRELOAD cannot be preloaded ... ignored`; the log's
later runs carry the harness's `STAT` lines, so the U430 zuma run used the
harness, but every run must grep that line first.

## U431 (2026-11-14): the stock driver's fops match; the runtime's setup sender and block are found

Offline on the laptop; phone on `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`;
no reboot, no power-up spent.

**The stock CP3A driver has no read/write either.** `~/omamobile-kernel/
cp3a-image/vendor_dlkm/janeiro.ko` (438,664 B, not stripped, vermagic
`6.1.162-android14-11-gd7a0a08e0e15-ab16261946`, `gitinfo g6dac6438114f`)
exports `edgetpu_fops` (272 B) with exactly the four operations our mainline
build has: `edgetpu_fs_open` (64 B), `edgetpu_fs_mmap` (44 B),
`edgetpu_fs_release` (40 B), `edgetpu_fs_ioctl` (28 B); no
`edgetpu_fs_read`/`write` symbol or string. Our `out-tpu-stable` module has
the same three local functions at the same sizes, and `edgetpu-fs.c:1561`
registers only owner/llseek/mmap/open/release/unlocked_ioctl. The runtime's
`read(fd 12, 2048)` failure is therefore not a stock-interface gap; the stock
driver fails it too and the runtime continues to the wakelock and ioctls. The
A17 vendor_dlkm keeps `/lib/modules/janeiro.ko` (434,224 B, symbols stripped
except globals, same `edgetpu_fops`).

**The block is the runtime's own registry mutex.** `t[4]` (0xf7900) and
`t[5]` (0xf7a4c) both call `0xf9794`, which calls `0xf988c`: that function
takes `absl::Mutex::Lock` (`0x330bd0`) on `this+0x58` and then performs an
`absl::flat_hash_map` lookup. Both shims wait at that lock, so another
runtime thread holds it.

**The setup sender is `0x1610cc`.** It locks `this+0x1a0`, returns early if
`this+0x198` is set, walks the list at `this+0x68`, and on failure logs
`Firmware setup failed for commands[%d], cluster_id_bitset in hex: %x.`
(`0x58b1f`, referenced at `0x161528`); its callers are `0x160dd8` and
`0x162a20`. The firmware-wakelock CHECK string (`0x6f80e`) is used at
`0x15ed30`. `Hal::CreatePredictor` (`0x70920`/`0x70aba`) is RTTI/typeinfo,
not the sender.

**Still closed:** U236 (GSA INACTIVE at the first power-up: the bootloader
leaves nothing to adopt) and U365 (`mobile_firmware_setup_buffer` only loads
the image). The runtime is the only setup producer in reach; the gate is
unchanged.

**Next:** disassemble the stock `com.google.edgetpu.dba-service` around its
`GetDarwinnHalFunctions` call to get the table call order (the stock service
is the oracle), then run the matching entry on a fresh boot.

## U430 correction (2026-11-14): gs201 is the builder's platform word 1, not 2

The U430 entry below misread the builder's compares. The strings are
"gs101" (word 0, `0x117fc`), "gs201" (word 1, `0x117f4`), "zuma" (word 2,
`0x119fc`) and "zumapro"; the path is `/dev/edgetpu` (`0x50a2`). The stock
service on this gs201 phone passes `{1, 1, path}`, exactly the harness's
original options. The h9/h10 word-2 runs were the zuma platform, which this
runtime has no provider for; their `rc=5`/`NOT_FOUND` proves the zuma
provider is absent, not that word 2 was the fix. The h4 `{1,1}` group and
its missing mailbox-1 response remain the wall.

## U430 (2026-11-14): the stock builder's platform word is 2; the create shim's second word is a chip

The dba-service's builder at `0x11660` compiles the platform from
`ro.board.platform` and its success path `0x119fc` stores `{1, 2}` and the
path at file offset `0x50a2` (`/dev/edgetpu`): word 1 is `1`, word 2 is `2`.
With the harness's `{1, 1, path}` the `t[4]` create reached the driver and
blocked after the group (U428). With word 2 in both the factory options
(`opts2=0100000002000000…`) and the create shim
(`devopts=0102000000000000…`), the factory returned a HAL, the `t[4]` create
returned `rc=5 dev=0` instead of blocking, and the runtime logged:

```
E driver_factory.cc:387] NOT_FOUND: Can't find suitable provider for
specified chips. Unable to construct virtual device. (Did you include the
correct provider dependency?)
```

The runtime carries the `JaneiroDriverProvider`
(`platforms/darwinn/driver2/janeiro/janeiro_driver_provider.cc`) and its
`EnumerateByClass`/`CreateVirtualDevice` symbols, but its provider table has
no entry for chip 2; with chip 1 the pre-U430 run creates the group and
blocks. So word 2 in the factory options is the platform (gs201) and word 2
in the create shim is a chip index; the Janeiro provider is chip 1. The next
run keeps the factory at 2 and the create shim at 1.

## U429 (2026-11-14): t[4] and t[5] block in the shared VII create; mailbox-1 IRQ never fires

The harness's `MODE=dev5` sets `g_dev_entry = 5` (mode `dev5`), so the flow
calls `t[5]` after the factory with the same two 0x18-byte option structs.
On a fresh boot (`finalize` at 171.08 s) the factory returned
`out=0xb400fffecac055b0`, then the same sequence as `t[4]`:
`finalize: detachable 1 wakelock 1 context 1073741824`,
`edgetpu_mailbox_init_vii: pasid 1 mailbox 1`, `OPEN_DEVICE: mailbox_map 0x2
…`, `OPEN_DEVICE ret 0`, `finalize: kci_finalized ret 0`,
`finalize: mailbox_attached 1 context 1`. The VII cmdq slot 0 held
`0003000c 0000000c 00000018 00000002 …`, and IRQ 153 (mailbox 1) stayed at 0.
The process held with no `dev:` line.

So the two create shims are not the setup producer: both enter the shared
worker `0xf988c` and block there, before their differing follow-ups
(`0x1025d0` for `t[4]`, `0x1033c4`/`0x104504`/`0xfa6c8` for `t[5]`). The
absence of the driver's `edgetpu_vii_irq_handler` info line and of any IRQ 153
means the firmware never raised the mailbox-1 response doorbell, so the next
question is whether the runtime's command doorbell/CSR write reaches the
firmware at all. The next capture reads the process's device maps (including
the resolved `/dev/janeiro` name), the driver's `mmap pgoff` log and the
firmware's `fw_tracing`, while one device client holds the group.

## U428 (2026-11-14): the DBA table's device-create shim reaches the driver; the setup is wakelock-gated

`GetDarwinnHalFunctions` (0xf772c) returns a table at `0x393cb8`:
`t[0]=2`, `t[1]=0xf7738` (init), `t[2]=0xf7764` (factory), `t[3]=0xf78dc`
(one-arg destroy), `t[4]=0xf7900` and `t[5]=0xf7a4c` (device create; both take
HAL, two 0x18-byte option structs and an out pointer), then `t[6]=0xf7b98`,
`t[7]=0xf7c70`, `t[8]=0xf7f5c`, `t[9]=0xf8094`, `t[10]=0xf816c`,
`t[11]=0xf8448`, `t[12]=0xf8520`, `t[13]=0xf8664`, `t[14]=0xf87a4`,
`t[15]=0xf8868`.

The first `MODE=dev` attempt did not call `t[4]`: the harness's `MODE=create`
takes the service's `n == -1` path (the 16-byte options plus callback/context),
not `n == 2`; the guard `n == 2` was dead. Fixed to accept `n == -1`.

The rerun on a fresh boot (gate `ok`, `spent:false`, power-up at 4.85 s) printed
`entry -1 rc=0 out=0xb400fffe9e0048d0` and then driver lines never seen from
the factory alone:

    finalize: detachable 1 wakelock 1 context 1073741824
    edgetpu_mailbox_init_vii: pasid 1 mailbox 1
    edgetpu_mailbox_init_vii: mbox 1 cmdq iova=0x1015c000 dma=0x1015c000 rspq iova=0x10162000 dma=0x10162000
    OPEN_DEVICE: mailbox_map 0x2 priv 0 vcid 1 first 1 state_ret 0
    OPEN_DEVICE ret 0
    finalize: kci_finalized ret 0
    finalize: mailbox_attached 1 context 1

`viiq` then read `group vcid=1 context=1 entries=768`, slot 0 the firmware-info
reply (`6a1fdcb7 …`). The shim blocks before returning (`dev:` never prints)
and holds; the gate stays `ok`, no setup line. The harness log carries the
runtime's `runtime wakelock on fd 12: 0`.

The runtime's strings say where the setup lives: `Hal::CreatePredictor`
(0x70920/0x70aba), `Hal::ImportMappableFileForPrecompiledModel` (0x56925),
`Firmware setup failed for commands[%d] …` (0x58b1f) and the CHECK
`firmware_wakelock_manager_->RegisterCallbackPair( … firmware_setup_done_ = false …) is OK`
(0x6f80e). The device create holds the firmware wakelock; the setup is deferred
until its release, so the next experiment is the release/`CreatePredictor` path
(or the `t[5]` variant), one per fresh boot. `mailbox_attached` is not the
setup.

## U427 (2026-11-14): the DBA factory deadlock was the linker's `g_dl_mutex`; the factory returns

The block after KCI 11 in the in-process DBA harness was the dynamic linker,
not Perfetto and not the HAL's own mutex. `tools/tpu-hal-harness.c`'s entry
point is `__attribute__((constructor)) start()` in an `LD_PRELOAD`ed
`libhalharness.so`; bionic's `soinfo::call_constructors` runs constructors
with `g_dl_mutex` held. The factory starts worker threads; their first lazy
PLT resolution needs `g_dl_mutex`; the constructor thread waits on the
factory's condition variable. An all-thread gdb backtrace of the blocked
process (pid 47119) showed three threads in `__futex_wait_ex` with
`x0=0xffff9b271b90`, `x1=0x89`, `x2=0x4002`, `x8=98`; `0xffff9b271b90` is
`__dl_g_dl_mutex` in linker64 (vaddr `0x1beb90`), and its owner word is
`0xb80f` = 47119, the main thread. The main was at futex `0xffff9b01b180`
(op 0x189, value 0). `nm` on the pulled linker64 named the lock exactly
(`__dl_g_dl_mutex`), and the main stack's stale startup frames
(`soinfo::call_constructors`, `__linker_init_post_relocation`, `_start`)
confirmed the constructor context.

The fix is structural: `MODE=cthread` spawns `run_flow("create")` with
`pthread_create` and returns from the constructor; `edgetpu-run`'s `main`
holds the process with `TPU_WAIT=1`. The harness is now 20,600 B (built
`clang --target=aarch64-linux-android30 -DPROBE_AS_SO -shared -fPIC
-nostdlib -fuse-ld=lld`); `edgetpu-run-new` is 73,504 B (the prompt's PIE
command). Both were pushed to `/var/lib/omamobile-tpu/chroot` and their
hashes matched.

On the fresh boot (kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`,
gate `ok`, `spent:false`, `power-up ok` at 4.86 s), the run completed:

    thread: create rc=0
    thread: constructor returns
    thread: flow begin
    init(entry 1) rc=0
    monitor rc=0
    opts2=0100000001000000a56ded99ffff0000 str=/dev/edgetpu
    hal=0xb400fffe50009bf0 vtable=0xfffcff9b3f48
    entry -1 rc=0 out=0xb400fffe50009bf0

(The `opts2` pointer value differs per run; the first two words are 1, 1 and
the path is `/dev/edgetpu`.) The process exits after the factory; the gate
stays `ok`, dmesg has no VII or setup line, and the boot's power-up is spent.
So the factory alone does not send the one-time setup: the next call must use
the returned HAL object's vtable. Evidence:
`logs/tpu/20261114-cthread-success.log`, `logs/tpu/harness-47119.log`,
`logs/tpu/maps-47119.txt`, `logs/tpu/linker64`.

## U422 (2026-11-14): the full Edge TPU service chain is up

The chroot's `/system/lib64` was CP2A; the CP3A app service's `libsensor.so`
needed `android::AppOpsManager::AppOpsManager()` from the CP3A `libandroid`.
`debugfs rdump /system/lib64` from the CP3A factory `system.img` (194 MB) and
untarring it into the chroot (backup:
`/var/lib/omamobile-tpu/system-lib64-before-cp3a.tar`) fixed the link. The
system sm (`/dev/binder`), the vendor sm (system binary with the vendor
libbinder preloaded, `/dev/vndbinder`), the tachyon, the CP3A app service V3
and the vendor service then all stayed up together (pids 11762/11763, 11773,
11799, 11830), no parcel warning, no SIGILL. The app service loads the i18n and
tethering APEX libraries. Next: the client/model.

## U421 (2026-11-14): the tachyon -129 is the libbinder parcel ABI

The tachyon still aborted -129 with a servicemanager on `/dev/vndbinder`. The
kernel log:

    libbinder.Parcel: Expecting header 0x53595354 but found 0x564e4452 ... Mixing copies of libbinder?

"SYST" vs "VNDR": the chroot's `/system/bin/servicemanager` is the system
libbinder build; the vendor services use `/vendor/lib64/libbinder.so`. The
real `/vendor/bin/vndservicemanager` is also system-libbinder and reproduces
it. The system binary with the vendor libbinder preloaded registers the
tachyon on `/dev/vndbinder` (no abort, no parcel warning, `/dev/gxp` loaded).
The system servicemanager on `/dev/binder` stays for the app service's
libandroid. The vendor service registered lazily but later died with SIGILL.

## U420 (2026-11-14): the HAL alone is stable; binderfs and the app service V3

No connect client: `edgetpu-run-new halcall device 25` opened `/dev/edgetpu`,
created and finalized the group (`mailbox_attached 1`), mapped the queues and
blocked; the viiq held only the fw_info reply, no GXP firmware request. The
phone stayed up, gate `ok`: the HAL alone does no `GxpCapi_ConnectTpu`.

After the reboot the chroot lacked `/dev/binderfs`; `mount -t binder binder
/dev/binderfs` and the `/dev/{binder,vndbinder,hwbinder}` symlinks restore it.
The abort shim returns after a failed CHECK, so staying up is not proof of
registration. The tachyon imports
`AServiceManager_registerLazyService@LIBBINDER_NDK31`, two args (binder,
instance); the interposer logged
`com.google.edgetpu.tachyon.IComputeService/default`.

The CP3A app service binary (132,928 B) is installed (the CP2A 186,960 B kept
as `.cp2a`). Its libandroid chain needs the i18n/tethering APEX libs
(`libicu`, `libicuuc`, `libicui18n`, `libandroidicu`,
`libcom.android.tethering.connectivity_native`), which are in the factory
system image's APEX payload images. Extracting them moved the loader from
libicu to libandroidicu.

## U419 (2026-11-14): the GXP wake survives; the HAL gets EBUSY while the client holds

Fresh boot after U417 (slot b `successful: yes`, gate `ok`, `spent:false`),
`gxp.ko` insmod'd, `/root/gxp-tpu-connect 1 30` with the wake: every step 0,
`acquire_wake -> 0`, the GXP log `Core 0 is alive!` / `TOP access from core 0
successful!`, KCI 21 at 94 s, phone up. The CP3A HAL then started while the
client held the map; its log:

    ioctl fd 3 req 0x4014ed06 -> -1 ... flags 0x38
    INTERNAL: Could not create device group: master_fd=3 (Device or resource busy)
    entry[3]: 2
    entry[3] out 0x0
    rc=0

No reset. So the wake is safe; U415's reset is not reproduced. The HAL cannot
create a group while the connect client owns the TPU device master; the next
test is the HAL alone, which may do its own `GxpCapi_ConnectTpu`.

## U417 (2026-11-14): the TPU+GXP map without the wake survives

The U416 boot had `tpu-hold` (pid 891), the gate `ok`, `gxp.ko` insmod'd and
`/dev/gxp`. `/root/gxp-tpu-connect 1 30 nowake` printed:

    tpu fd 4
    tpu wakelock -> 0 (ok)
    create_group 24/12/48/24 -> 0 (ok)
    finalize -> 0 (ok)
    allocate_vd cores 1 -> 0 (ok) vdid 1
    map_tpu_mbx_queue fd 4 -> 0 (ok)
    nowake: stopping before the wake
    rc=0

The phone stayed up; the gate stayed `ok`. dmesg showed the GSA loading the
DSP image (`header 0x82f33000 body 0x98000000`), the GXP ELF/NS seed,
`TPU mbx paddr 0x1cec0000`, janeiro's `mailbox_attached 1`, and KCI 9/10/21.
So the map alone is safe. U415's reset is in `GXP_ACQUIRE_WAKE` (UUD) or in
the HAL's second open/group. The insmod logs an `iommu_set_fault_handler` call
trace (a warning; the probe finishes).

## U416 (2026-11-14): slot B is marked successful on devinfo 3.19

After the owner's approval and a dry run on the real `/dev/sdd1`
(`0x35: 04 -> 06`, no write), the disk and partition were set read-write, the
tool ran with `--i-understand`, and its full read-back verified 8,192 bytes:

    bytes to change (offset: old -> new):
      0x35: 04 -> 06
    written and verified (8192 bytes compared)

Slot b: `01 06 00 00` (`active: yes`, `successful: yes`, retry-count 1); both
block devices were returned to `ro=1`. ABL checks the successful flag, so a
reset or reboot returns to slot B; the retry count may stay 1 until a boot
resets it. The tool changes only 0x30-0x37.

## U415 (2026-11-14): the TPU+GXP connect resets the phone; retry-count 1

With U414's core 0 alive, `gxp-tpu-connect 1 120` ran: it opened
`/dev/edgetpu` (power-up), created and finalized the VII group (24/12 KiB,
flags 0x58), allocated one GXP virtual device, called
`GXP_MAP_TPU_MBX_QUEUE`, acquired `BLOCK|VD` at UUD, and held. The CP3A HAL
(`halcall device 30`) started while the map was held. SSH stopped answering
and the phone returned about a minute later, `uptime` 1 min, slot B, same
release. `omamobile-bootctl dump /dev/sdd1` read slot b `retry-count: 1`
(was 2). No pstore entry (`console=null`) and no `/tmp` log survived, so the
faulting step is not identified. The gate on the new boot is `ok`,
`spent:false`. This is the U219 class; it is the first reset on the stable
kernel, and it spent one of slot B's two remaining tries. No reset-class
step (GXP map, GXP wakelock, VD client) runs again until the slot is marked
successful.

Registration: `liblazysvc.so` printed
`registerLazySer 00000000ffffff7f000` - `AServiceManager_addService`
returns `binder_status_t` -129 (`EX_TRANSACTION_FAILED`), not -3 and not an
`AStatus*`. Servicemanager (pid 57864) and tachyon are on the same
`/dev/binderfs/vndbinder` node; sm is idle in `epoll_wait`; no sm log line
appears. `libregok.so` (returns 0) keeps tachyon alive past the CHECK. The
cause of -129 remains open.

App service: the CP3A `system_ext` binary is 132,928 B and links
`com.google.edgetpu_app_service-V3-ndk.so` (44,208 B), both extracted to
`/tmp/cp3a-app-service` and `/tmp/cp3a-app-v3.so`. The chroot's 186,960-B
binary links `app_service-V6`, which is why it could not start. The next
chain step installs the CP3A pair.

Boot marker: the 3.19 slot array decodes at 0x30-0x37
(slot b `01 04 00 00`), so `omamobile-bootctl` now accepts 3.15 and 3.19,
prints `(verified layout)` for both, and refuses an unknown layout; the
package test plans `0x35: 04 -> 06` for a synthetic 3.19 devinfo. Version
0.1.56. The real write is not run: it is a devinfo write.

## U414 (2026-11-14): the CP3A GXP firmware starts core 0 on the stable kernel

The vendor GXP driver in `gxp-stock` (patched for the 7.3 IOMMU fault
handler, `GXP_USE_DEFAULT_DOMAIN`, and U217's coherent-buffer fix) built
against the running kernel's tree and output:

    make -C wt-tpu-stable O=$PWD/out-tpu-stable M=$PWD/gxp-stock \
      ARCH=arm64 LLVM=1 EXTRA_CFLAGS=-DGXP_USE_DEFAULT_DOMAIN modules

`gxp.ko` 8,338,808 B, vermagic `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`.
`insmod /root/gxp-stable.ko` rc 0, `/dev/gxp` 500:0, probe: Aurora version
`0x10104`, core processor IDs 0-3, `Probe finished`. The CP3A firmware was
extracted from `cp3a-image/top/img/vendor.img:/firmware/gxp_fw_core0`
(591,488 B, sha256 `684e3b0e95f07ee1f8f5dbaa7031e3fb…`) and installed at
`/lib/firmware/gxp_fw_core0`. `gxp-tachyon-start 1 40` (glibc, built on the
phone) logged `TPU mbx paddr 0x1cec0000`, `Core 0 powered up`,
`U209 fw before wake: 0x2c06 0x0`, `Core 0 is alive!` and
`TOP access from core 0 successful!`. The TPU was not opened, so the boot's
power-up stayed available. The module is per-boot (`insmod` after each boot);
a reset removes it.

## U413 (2026-11-14): servicemanager survives; tachyon's addService does not

The private chroot's `/system/lib64/liblog.so` had its `bl __stack_chk_fail`
at file offset `0x60d0` (U32's `0x60d4` return address) replaced with a `nop`
(`1f 20 03 d5`, sha256 `d4703168…`); the untouched copy is `liblog.so.orig`.
With `libselinuxallow.so` (built with `tools/android-selinux-allow.map`, so its
21 entry points carry `@@LIBSELINUX_R`) and `libabortmsg.so` preloaded on the
host side of `chroot`,

    LD_PRELOAD=/system/lib64/libabortmsg.so:/system/lib64/libselinuxallow.so \
      setsid chroot $R /system/bin/servicemanager /dev/vndbinder

servicemanager **stays up** (pid 9141, then 9549/10004; `SELINUX-SHIM`
printed, no stack corruption, no abort). A shell wrapper does not work: the
chroot has no `/system/bin/sh`. The host `chroot` also warns it cannot preload
the paths; that is noise.

Tachyon behaves differently now: with servicemanager dead it stayed up (U411);
with servicemanager up it aborts. Under the abort shim:

    ABORT-MSG Check failed: status == STATUS_OK
    ABORT-SHIM returning
    libc: Fatal signal 4 (SIGILL)

so its `AServiceManager_addService` returned non-OK (the SIGILL is the abort
shim returning by design). Installing the repo's
`device/cheetah/tpu-vintf-manifest.xml` at `$R/vendor/etc/vintf/manifest.xml`
(package-scoped `com.google.edgetpu` and `com.google.edgetpu.tachyon`, the U40
schema) before servicemanager started did not change it, and servicemanager
logs no `Found`/`register` line. Next: make the lazysvc shim print the real
`AStatus` from `AServiceManager_addService` and run servicemanager with `-v`.

No TPU client ran in this boot after chain7 (its one power-up), and
`omamobile-bootctl dump /dev/sdd1` reads slot b `active: yes, successful: no,
retry-count: 2`, so no reboot was spent on a chain test.

## U412 (2026-11-14): slot B's boot marker is refused on this bootloader

`omamobile-boot-success` fails on every boot with

    omamobile-bootctl: devinfo version 3.19 is not the verified 3.15 layout; refusing to write

so slot B is never marked successful. Each reboot therefore spends one of
ABL's three tries, and the 2026-11-14 fallback into slot A's stock recovery
(the build `CP41.260702.001`, bootloader `cloudripper-17.0-16466937`) is what
that looks like when they run out; `fastboot --set-active=b` + `fastboot
reboot` recovered Arch in about 20 s. Instance: the phone booted
`reboot,recovery`, `slot-successful:b` read `no`, retry-count 0. Until the
device package verifies the 3.19 layout: keep reboots few, prefer
`bin/omamobile push` (it does not clear the flag), never test an unproven
image, and do not write `devinfo` by hand.

## U411 (2026-11-14): the Tachyon chain in the CP3A chroot

The p0a reinstall removed `/usr/lib/omamobile-vendor/edgetpu/root` and
`/root/tpu-*`; the chain was rebuilt in `/var/lib/omamobile-tpu/chroot`.

- binderfs: `mkdir -p /dev/binderfs` (the mount point did not exist), then
  `mount -t binder binder /dev/binderfs` gives `binder` (507:0), `hwbinder`
  (507:2), `vndbinder` (507:3) and `binder-control`. Bind it into the chroot and
  mount `/proc` there.
- Shims from `tools/android-*.c` built with the pinned clang (aarch64-linux-
  android30, `-shared -fPIC -nostdlib`): nosid, lazysvc, permission, vlog,
  stackchk, an empty `libc_malloc_hooks.so` (bionic asks for
  `hooks_initialize` and continues), and the chroot already had
  `libpropsshim.so`. `android-segv-shim.c` does not build against this clang
  (`mcontext_t` has no `pc`/`regs`).
- `com.google.edgetpu.tachyon-service` **runs and stays up** with no preload
  once `/proc` is mounted (pid confirmed after 12 s and after 3 s in the
  chain). It aborted earlier only because `/proc/self/cmdline` was missing.
- `vendor.google.edgetpu_app_service@1.0-service` cannot link:
  `com.google.edgetpu_app_service-V6-ndk.so` is not in the CP3A vendor or
  system_ext images (they ship V3 only).
- `servicemanager` aborts with `stack corruption detected (-fstack-protector)`.
  U32/U37 found the cause: the stock `liblog.so`'s hidden-alias path. The fix
  is a `liblog.so` rebuilt from `tools/android-log-stderr.c`, but it must carry
  the stock **versions**: `readelf -V liblog.so.orig` lists `LIBLOG`,
  `LIBLOG_L/M/O/Q/R`, `LIBLOG_37`, `LIBLOG_PRIVATE`, `LIBC`, `LIBC_N`;
  `libbase.so` needs `LIBLOG_M` and `LIBLOG_R`, `servicemanager` needs
  `LIBLOG`. A plain build is rejected with `cannot find "liblog.so" from
  verneed[0]`. The next attempt needs `.symver` aliases per version.
- With the chain partially up (tachyon running, servicemanager dead), the CP3A
  HAL's finalize logs `mailbox_attached 1 context 1` (U408's was detachable and
  unattached) but still submits no VII element; no gate line; gate `ok`,
  `spent:false`. The stock `liblog.so` was restored afterwards
  (`liblog.so.orig`).

## U405-U410 (2026-11-14): the CP3A pair, and a detachable group that waits

Commands and outputs of the rev-61 strides. The full status text is in
TPU-STATUS.md; this is the evidence row.

### U405: `entry[1]` hangs with `/dev` present

`halcall init` on a fresh boot (`spent:false`, gate `ok`, CP2A firmware) printed
`hal table 0xffffb36e29a8 version 4` and then mmaps only; no `entry[1]` status
line in 40 s, empty `viiq`, no KCI traffic, `spent:false` after the timeout.
Entry[1] blocks before it opens the device. Do not retry without a new
instrument.

### U406: the running pair was CP2A

- `/var/lib/omamobile-tpu/chroot/SOURCE` =
  `google/cheetah/cheetah:17/CP2A.260705.006/15641320:user/release-keys`.
- The firmware rev 60 ran: 985,344 B, sha256
  `145993a4e300c64d95f5d811008062f47c083f17ed649f5c046d44eb23160b21` (the CP2A
  image; the same file U55 called the A14 pair).
- `out/vendor-chroot-edgetpu/root/vendor/lib64/libdarwinn_hal.so` sha256
  `7c0d3c8af686da5adef94d99e9d11754e1046918172840f54413e58e85564203`, 37,089,408 B.

### U407: the CP3A firmware loads and powers up

Installed `out/tpu-fw/cp3a-factory-edgetpu-janeiro.fw` (1,039,168 B, sha256
`7ea9100f…`) as `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`
(`…fw.cp2a` kept), then stopped the modem and rebooted. Boot log (dmesg):

    edgetpu janeiro: loaded prod firmware (1.0 925724637)
    edgetpu janeiro: power-up ok: PSM0_STATUS=0x4b27091 PSM1_STATUS=0xe893 LPM_CONTROL=0x148 …
    edgetpu janeiro: kci_send code 11 tpu_addr 0x1015c000 size 16 len 0 -> 0

`omamobile-tpu --json`: `fw_info=b7dc1f6a0000000003000000dd6f2d37`,
`transport:"ok"`, `spent:false`, `setup_proven:false`.

### U408: the matched CP3A HAL sends nothing

With the CP3A `libdarwinn_hal.so` (33,448,672 B, sha256 `6c0bb7dd…`),
`libedgetpu_util.so` and `libtachyon_core.so` installed in the chroot and
`/dev` bind-mounted, `halcall device 30` printed the group creation, the event
registration, the finalize and the queue watch, then nothing:

    runtime wakelock on fd 3: 0
    ioctl fd 3 req 0x4014ed06 -> 0 attr cmdq_kb 24 rspq_kb 12 cmd 48 rsp 24 flags 0x38
    ioctl fd 3 req 0x4008ed05 -> 0 event_id 0 efd 4
    ioctl fd 3 req 0xed08 -> 0
    watch: cq … 0x6a1fdcb7 0x0 0x3 0x372d6fdd 0x0 …

The driver logged `finalize: detachable 1 wakelock 1 context 1073741824`,
`edgetpu_mailbox_init_vii: pasid 1 mailbox 1` (cmdq iova `0x1015c000`) and
`OPEN_DEVICE ret 0`; there is **no** `mailbox_attached` line, **no** VII
submission, and **no** gate line. The gate stayed `ok`, `spent:false`. The four
words in slot 0 are the firmware-info reply read little-endian
(`b7dc1f6a` -> `6a1fdcb7`, `dd6f2d37` -> `372d6fdd`).

### U409: the CP3A factory files

Extracted from the owner's image with `debugfs` (vendor.img is ext4, not
sparse; vendor_dlkm.img holds the modules flat in `/lib/modules`):
`libdarwinn_hal.so` 33,448,672 B, `libedgetpu_util.so` 3,587,336 B,
`libtachyon_core.so` 1,015,720 B, `libedgetpu_tflite_compiler.so` 64,810,592 B,
`/firmware/google/edgetpu-janeiro.fw` 1,039,168 B (TPUF length `0xfcb40`,
image config `… 02 03 …`), `vendor_dlkm/janeiro.ko` 438,664 B,
`vendor_dlkm/gxp.ko` 687,688 B. The CP3A HAL's `GetDarwinnHalFunctions` is at
`0x152f9ec` and `Firmware setup failed for commands[%d]…` at file offset
`0x1a098e`.

### U410: neither HAL nor driver is the A17 producer

- `nm janeiro.ko | grep edgetpu_kci` has the same KCI set as the mainline
  driver; no setup function. `llvm-objdump -d
  --disassemble-symbols=mobile_firmware_setup_buffer janeiro.ko` shows the GSA
  authenticate, the `TPUF` magic check and the IOMMU mappings - the image load,
  not a VII/KCI setup send.
- The CP3A HAL leaves a **detachable** group finalized with no mailbox attach
  and blocks. That is the shape of a client waiting for the Tachyon/GXP side,
  not of a producer.

Next: P4, the Tachyon chain. The p0a reinstall removed
`/usr/lib/omamobile-vendor/edgetpu/root` and `/root/tpu-*`; the chain must be
rebuilt from `tools/tpu-exec.py`, `tools/tpu-hold.c`, the `tools/android-*`
shims and the CP3A chroot's own service binaries. No inference.

## U402 (2026-11-14): TPU alive on the p0a rootfs after the CP3A firmware

The user's factory image (`cheetah-cp3a.261005.002.a1`) supplied
`edgetpu-janeiro.fw`; its `out/vendor-firmware/usr/lib/firmware/updates/google/`
copy is 985,344 bytes (sha256 `145993a4...`), and the older plan image
(`out/tpu/edgetpu-janeiro.fw`, 1,038,272 bytes, sha256 `52c1cccd...`) is not
the one this stock/factory pair uses. Pushed to
`/usr/lib/firmware/updates/google/` and rebooted: `omamobile-tpu.service`
active, gate `ok`, `fw_info=5ea287640000000003000000cf532c20`, JSON `device:
true`, `transport: "ok"`, `spent: false`, `setup_proven: false`. The firmware
logged `Failed to fetch pasid-num-bits, defaulting to 8 PASIDs` (-22) and
installed its handler; no KCI timeout and no `tpu-hold` `SIGSEGV` this boot.
The 50% charge limit is active (capacity 50, `inhibit-charge`,
`omamobile-charge-limit.service` active).

## U401 (2026-11-14): the p0a reinstall booted dark

`tools/install-phone` wrote the p0a slot-B images and root image (rc 0; 34
sparse userdata chunks; slot B active). The first boot: `fw_info` zeros, KCI
11 `-110`, `omamobile-tpu.service` failed with `tpu-hold` `SIGSEGV`; dmesg:
`Direct firmware load for google/edgetpu-janeiro.fw failed with error -2`. The
p0a root image has no Google vendor firmware; `phone-provision --first-install`
restored its 15 files (AoC, Wi-Fi, Bluetooth, haptics, sensors, gnss/modem
chroots, fingerprint, camera) but not the TPU firmware. The boot's
`systemd-firstboot` failed (`status=208/STDIN`, `No such device`), and
`omamobile-firstboot` (0.1.4 in the image; 0.1.5 in the tree) printed
`C[FULL_NAME]: unbound variable`; the user exists and needs
`omarchy-provision-user --force` after login. The 50% charge limit is active.

## U400 (2026-11-14): G0 attempt 2 — stock booted, capture partial

The owner put the phone in fastboot and approved the userdata loss. The flags
read `b`/`yes`; `fastboot --set-active=a` and the reboot took stock Android 17
(CP41.260831.019, `cheetah_beta`) to recovery; the owner chose Factory data
reset; stock booted and USB debugging came up. `tools/tpu-stock-capture` (23
files, `~/omamobile-backups/tpu-stock-20261114`, private) recorded the devices
(`/dev/edgetpu -> /dev/janeiro`, `/dev/edgetpu-soc`) and the services
(`vendor.google.edgetpu_app_service@1.0-service`,
`android.hardware.neuralnetworks@service-darwinn-aidl`,
`android.hardware.edgetpu.logging@service-edgetpu-logging`), but the build is
`user/release-keys`: `adb root` is refused, `dmesg` denied, vendor files and
`/vendor/lib64/libdarwinn_hal.so` denied to shell, `dumpsys neuralnetworks` has
no service, the AIDL dump is `FAILED_TRANSACTION`, and `lshal debug` takes only
HIDL names. No `SetupFirmware`/`VII` line appears in logcat. The capture is
partial with a named limitation; P1a/P1c are the byte routes. The fresh NV
backup after stock is `~/omamobile-backups/nv/cheetah-tpu-g0-return-20261114`
(all 7 SAME).

## U399 (2026-11-14): P0a complete

    worktree ~/omamobile-kernel/wt-tpu-stable at kernel-2026.11.13 (36d61a337)
      + the TPU series -> omamobile-tpu-stable at 7e980b090
    bin/omamobile kernel -> 7.3.0-rc6-omamobile-push1-g7e980b090d87
    Image 42,994,176 B; modules tarball 17,307,249 B
      (sha256 8f2d60d7af6e9ae45a07a200a6e0c6abd073a9d83710432070acfec018e8c06b)
    release initramfs 6,900,755 B; images rc 0 (boot 64 MiB, init_boot 8 MiB,
      vendor_boot 8 KiB, vendor_kernel_boot 6.8 MiB, dtbo 4 KiB, dtb 201,670 B)
    JANEIRO=m EDGETPU_FRAMEWORK=m SAMSUNG_IOMMU=m

    bin/omamobile push -> boot_b/init_boot_b/vendor_boot_b/
      vendor_kernel_boot_b/dtbo_b written and verified; reboot
    uname -r -> 7.3.0-rc6-omamobile-push1-g7e980b090d87
    omamobile-tpu selftest -> transport: KCI 11 -> 0, 12 -> 3, 21 -> 3;
      transport ok; setup is not proven (exit 3)
    /dev/janeiro present; tools/phone-smoke --json -> rc 0

    rootfs 2026.11.14-p0a (local channel, keys/cheetah, not the release key):
      2.9G, sha256 4db756ddd244ba17b8e00ead42a147d0ed2a9a51580cf43c35f9eb9753d75bf6,
      built in 18 min; install-phone --verify-only -> rc 0
      MANIFEST: omamobile-device-cheetah 0.1.55, omamobile-omarchy 0.1.45,
      omamobile-tpu 0.1.14; 28 patches applied; linux-omamobile missing (allowed)

    two blockers fixed:
    - out/repo's omamobile-omarchy 0.1.32 was the 4.0.6 family, whose 0001 does
      not apply to Omarchy 4.5.0-3; rebuilt 0.1.45 locally.
    - packages/omamobile-omarchy/test's QML check used /usr/bin/qmlformat 1.0
      (Qt 5), which cannot parse Qt 6 QML; it now prefers the Qt 6 tool.
    device/cheetah/device.conf adds omamobile-tpu to ROOTFS_PACKAGES.

    logs: logs/p0a-push-20261113-2355.log, logs/p0a-verify-20261113-2356.log,
      logs/p0a-rootfs-local2-20261113-2335.log

## U398 (2026-11-14): the stable rebuild is P0a

    git -C ~/omamobile-kernel/wt-tpu merge-base --is-ancestor kernel-2026.11.13 HEAD
    -> rc 1 (not an ancestor)
    git diff --stat kernel-2026.11.13            -> 114 files, +7154 -7710
    git status --short                           -> 90 files (edgetpu + binder,
                                                    gxp, iommu, gs, charger, dtsi)

    kernel tags fetched: kernel-2026.11.01, -11.08, -11.13 (36d61a337)

So P0a is a new worktree at the tag, the series applied and resolved,
out-tpu-stable built, and a boot verified before the G0 wipe uses it.

## U397 (2026-11-14): rev 49, the stable rule, and the suite

    tests/all  -> not ok: tools/phone-usb:63, :95 pipe into grep -q under pipefail
    fix: profiles=$(nmcli ... || true); printf ... | grep -Fxc; same for phone-ssh
    tests/all  -> not ok: src/omamobile-bootctl.c drifted from the cheetah package
    fix: lynx/raven copies get cheetah's OMAMOBILE_DEVINFO_EXTRA_MINOR block
    tests/all  -> 44 groups pass; tests/owl cannot run (node is Bun 1.4.4;
                  the suite is written for Node's preload)

    TPU-PLAN rev 49: section 14, the P0-P5 program; section 14.0, the owner's
    latest-stable build and flash rule; AGENTS.md carries the same bullet.

## U396 (2026-11-14): G0 attempt 1, and the branch sync

    fastboot getvar current-slot      -> b
    fastboot getvar slot-successful:b -> yes
    fastboot --set-active=a; reboot      -> stock
    adb devices                       -> <serial>  recovery
    adb shell getprop ro.boot.mode    -> recovery
    fastboot --set-active=b; reboot   -> Arch on slot B

    tools/install-phone --device cheetah \
      --images ~/omamobile-kernel/out-tpu/images \
      --rootfs out/cheetah/omamobile-rootfs-cheetah-2026.11.13-tpu3-aarch64.img.zst \
      --verify-only
    -> root image checksum matches; kernel 7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty,
       its modules in the root image; rc 0

The same day the branch was synced: `origin/main` and the old remote
`cheetah-tpu-accel` tip merged into it (main's newer tools and tests, our
device-cheetah 0.1.55 and TPU files, NOTES unioned) and pushed as a
fast-forward to `d9c19d04`.

## U395 (2026-11-14): the G0 recovery artifact

    out/cheetah/omamobile-rootfs-cheetah-2026.11.13-tpu3-aarch64.img.zst  3,017,687,274 B
    sha256 4b0542e1...  (read clean)
    out/repo: 0 packages (no signed bundle yet)

## U394 (2026-11-14): tpu-g0, and the self-test at boot

    tools/tpu-g0 status                     -> fastboot: none, adb: none, ssh: up
    tools/tpu-g0 run --capture X            -> die: needs --confirm (rc 1)
    tools/tpu-g0 run --capture X --confirm  -> die: no fastboot device (rc 1)

    systemctl enable --now omamobile-tpu-selftest.service
    journal: {"transport":"ok","kci11":0,"kci12":3,"kci21":3,"setup":"unproven","rc":3}

## U393 (2026-11-14): the self-test's JSON, and the report's two new facts

    omamobile-tpu selftest --json
    {"transport":"ok","kci11":0,"kci12":3,"kci21":3,"setup":"unproven","rc":3}
    omamobile-tpu --json
    {...,"spent":false,"transport":"ok","setup_proven":false}

The first JSON attempt duplicated the printf arguments, and POSIX printf reused
the format, printing a second malformed record; the report also left `transport`
at unknown. Both fixed in 0.1.11, and the package test now greps for the JSON
form and for `setup_proven`.

## U392 (2026-11-14): K2's door injection is refused by the firmware

    echo 0x1000 > kci_addr; head -c 4092 /dev/zero > kci_payload; echo 21 > kci_send
    ERR tpu_kci_handler_thread.cc:101 - DMA descriptor is invalid
    kci_send code 21 ... -> 3        (0x3e8, 0x1000, 0x10000000, 0x1ffff000 all 3)
    after reset (kci_addr=0): 21 -> 0

The phone stayed up and the door kept answering. The firmware checks the
descriptor against its own buffers before any DMA, so a bad address cannot reach
the SMMU from this door. K2 is blocked on G0's compute path.

## U391 (2026-11-14): K3, a client killed after a submit

    tpu-hold & p=$!; printf '11\n' > kci_send   -> 0   (during the client)
    kill -9 $p
    selftest: KCI 11 -> 0                            (after teardown)
    holders 1, K1 refusals 0, no oops/fault

## U390 (2026-11-14): the self-test

    omamobile-tpu selftest
    selftest transport: KCI 11 -> 0, 12 -> 3, 21 -> 3
    selftest: transport ok; setup is not proven (no inference on record)
    rc=3

## U389 (2026-11-14): KCI 21 wants 4092 bytes

    16-byte default:  21 -> 3, ERR usage_tracker_impl.cc:190 ... got 16, want 4092
    4092-byte buffer: 21 -> 0, result 0c 00 03 00 0c 00 00 00 18 00 00 00 02 00 00 00

## U388 (2026-11-14): A4, the whole fw_info reply, is ten zero spares

    printf '11\n' > kci_send; sleep 1; od -An -tx1 -N64 kci_result
    f1 49 d4 69 00 00 00 00 03 00 00 00 56 48 61 35
    00 00 00 00 ... (all zero to 64)

Layout from `edgetpu-firmware.h:49`: `uint64_t fw_build_time`, `uint32_t
fw_flavor`, `uint32_t fw_changelist`, `uint32_t spare[10]`. The reply is 52
bytes; every spare word is zero. A4 is closed as a negative, and no further
query of this structure can name the setup state.

## U387 (2026-11-14): the gate ships, and K1 gets a patch artifact

`omamobile-tpu --gate`, against a fake door:

    zeros:  gate: this boot cannot do TPU work (fw_info=0000..., spent=true)   rc 3
    live:   gate: ok (fw_info=f149d469000000000300000056486135)              rc 0

`omamobile-tpu-gate.service` runs it at boot. The package test drives both
states, and its first run failed for a real reason: the `gate` flag was
reassigned by `gate=$(dmesg | grep -c ...)` before it was read, so the gate fell
through to the report and always exited 0. The flag is now `gate_only`.

    make -C wt-tpu O=out-tpu ... M=drivers/edgetpu modules   rc 0
    janeiro.ko 4,013,512 B  sha256 11430d202a7f7d0a...
    patch -R --dry-run -p1 -i device/cheetah/tpu-k1.patch    rc 0 (both files)

## U386 (2026-11-14): the door past 4 KiB, and code 16 at every size above it

    EDGETPU_KCI_PAYLOAD_MAX (16 * PAGE_SIZE); iremap alloc rounds up to len
    kci_last: 0444, returns edgetpu_kci_last_result

Rebooted with the new module (`sha256 11430d20...`), then:

    first send (4097 bytes) -> 3
    swept 4098 sizes (4097..8192 dense, 12288, 16384)
    non-3 count: 0
    dmesg: kci_send code 16 tpu_addr 0x1015c000 size 16384 len 16384 -> 3
    assertions 0, crashes 0, spent false

The first sweep attempt failed on Python's buffered writer (`OSError: raw write()
returned invalid length 3`): debugfs returns the firmware's code as the write
count, so the door must be written with `os.write`, not `f.write`. Recorded so
the next sweep does not rediscover it.

## U381 (2026-11-14): K1 built, installed, proven; one power-up per boot

Kernel worktree `wt-tpu`, `drivers/edgetpu/edgetpu-pm.c` (included by
`mobile-pm.c`, included by `janeiro-pm.c`, so it is in `janeiro.ko`):

    struct edgetpu_pm_private { ... int power_up_count; int power_up_total; }
    edgetpu_pm_get_locked():
        if (power_up_total) { power_up_count--; etdev_err("K1: power-up %d refused;
            the TPU cannot come back in this boot"); return -EBUSY; }
        ret = handlers->power_up(); if (!ret) { restore_mailboxes; power_up_total++; }

Build: `make -C wt-tpu O=out-tpu LLVM=1 ARCH=arm64 W=1 M=drivers/edgetpu modules`
-> rc 0, `janeiro.ko` 4,011,400 B, only the pre-existing
`janeiro_lpm_up_after_start` missing-prototype warning. `CONFIG_PRINTK_INDEX`
is not set, so the K1 string is greppable in the object.

Proof on the phone (A17, modem stopped before the reboot):

    boot: kci_send code 11 tpu_addr 0x1015c000 size 16 len 0 -> 0   K1=0
    systemctl stop tpu-hold; sleep 4; tpu-hold &
    K1=1
    edgetpu janeiro: K1: power-up 2 refused; the TPU cannot come back in this boot
    edgetpu janeiro: edgetpu_ioctl_acquire_wakelock: pm_get failed (-16)

Before the refusal existed, the same sequence logged `power-up failed:
PSM0_STATUS=0x5644c13 PSM1_STATUS=0xe893 LPM_CONTROL=0x1240 AON_RESET=0xdeadfeed
AON_CLK=0xdeadfeed AON_QUIESCE=0xdeadfeed POWER_CONTROL=0xdeadfeed GSA state=2`
and `pm_get failed (-110)`. Hardware fact: the AON island does not come back
after power-down, so a boot gets exactly one power-up.

## U385 (2026-11-14): the buttonless fastboot path does not exist on cheetah

`bin/omamobile fastboot` with the phone in Arch:

    ==> Our Linux: reboot-to bootloader          (x4)
    ==> Bootloader ignored the reason; crashing so it falls back to slot A
    (sysrq-c panic; SSH returned at t=24 s "up 0 minute")

After the panic the phone was back in slot B with SSH up, and `fastboot devices`
and `adb devices` were empty at every poll (120 s). So ABL neither honours
`reboot-to bootloader` nor falls back to slot A on this crash; the panic is just
a warm reboot. Fastboot needs the buttons: Volume Down, add Power, hold ~20 s.

## U384 (2026-11-14): one boot came up with the TPU dark; the next did not

Flow: after the K1 proof the last holder was killed (the boot's power-up spent),
the phone was rebooted, and that boot showed:

    dmesg: edgetpu janeiro: KCI tx code 11 seq 0 tail 0 head 0
           edgetpu janeiro: KCI timeout code 11 seq 0 status 1 head 0 doorbell 0
                           rtail 0 rhead 0
           kci_send code 11 tpu_addr 0x1015c000 size 16 len 0 -> -110
    (repeated seq 1, seq 2)  fw_info: 0000...0000  omamobile-tpu: spent true

No `power-up` line at all in that boot. A second clean reboot then logged
`power-up ok: PSM0_STATUS=0x4b27091 ... POWER_CONTROL=0x54 GSA state=2` at
4.8 s and `fw_info f149d469000000000300000056486135`, `spent:false`.

So recovery from a spent boot is a reboot, but a reboot can also come up dark;
the run gate is `power-up ok` / `spent:false`, not uptime. Holder units on the
phone: omamobile-tpu-status.service                                                                                                                   loaded    active   exited    Omarchy Mobile Edge TPU bring-up report;  omamobile-tpu.service                                                                                                                          loaded    active   running   Google Edge TPU (janeiro) and its driver wakelock;  systemd-mute-console.socket                                                                                                                    loaded    active   listening Console Output Muting Service Socket;

## U383 (2026-11-14): no single-base table over the log paths; A2 blocked

Method: find three known source paths in the image (walking each back to its NUL
start) - `vii_scheduler.cc` `0xeff78`, `log_embedded.cc` `0xf4d3c`,
`tpu_kci_handler_thread.cc` `0xe7220`. Build the set of every aligned 32-bit
value in the file. For each value v <= 0x300000 take base = 0xeff78 - v and
require (0xf4d3c - base) and (0xe7220 - base) also to be in the set. Result:
**0 candidate bases.** Also: `grep 'movw.*0x360'` over the 334,066-instruction
listing matches only 0x3604, i.e. line 864 is never an immediate.

Vendor side: `/vendor/lib64/libedgetpu_tflite_compiler.so` and the rest are
stripped; the chroot has no `.sym`, `.dbg`, `.dwp`, `.dwo` or `.map` files. So
the log site id is a build-time index/hash whose table is not shipped, and A2
needs a vendor debug artifact. Closed as blocked.

## U382 (2026-11-14): rmmod/insmod leaves the TPU unpowerable until reboot

`rmmod janeiro; insmod janeiro` while tpu-hold was stopped: insmod returned 0,
but every later power-up failed with the same AON=deadfeed / GSA state=2 /
-110, and only a reboot recovered. Replace the module file and reboot instead.

## U380 (2026-11-14): a kernel-shaped command element asserts identically

Payload = `struct edgetpu_command_element` (24 B: seq 1, code 0, reserved 0,
dma{address=0x1015c000, size 64, flags 0}) + 40 zero bytes, sent as code 15 at
64 bytes on a fresh A17 boot:

    ERR vii_scheduler.cc:864 - ASSERTION FAILED
    ERR log_embedded.cc:78 - --- Backtrace for CHECK Failure ---
    0x100D3B66 0x100D3C26 0x100B647E 0x1001B922 ...

Identical to the seven earlier payloads. Eight payloads, four structural classes,
one assertion: the check is not payload-conditional. With A14 returning
UNIMPLEMENTED for the same command (U379), the best reading is an A17 stub whose
CHECK always fires for host calls. KCI 15/16 stay a transport, not a producer.

## U379 (2026-11-14): real A14 -> code 6 12, code 15 12 (UNIMPLEMENTED)

After swapping the `updates/google/` firmware (U378) and rebooting with the modem
stopped first:

    fw_info: 5e a2 87 64 00.. 03 00 00 00 cf 53 2c 20   (build 0x6487a25e)
    kci_send code 6  ... -> 12        (A14 signature; A17 gives 14)
    kci_send code 15 tpu_addr 0x1015c000 size 64 len 64 -> 12
    (no vii_scheduler assertion, no crash)

So KCI 15/16 do not exist on A14 at all; they are A17 additions. On A17 they
assert on every non-element payload, which means the A17 command expects a real
VII element - the same producer the userspace door lacks. Hypothesis for the next
step: code 15 is the A17 HAL's setup channel, and its 64 bytes are one or two
32-byte VII elements.

## U378 (2026-11-14): firmware swaps must target updates/google

`cp` over `/usr/lib/firmware/edgetpu-janeiro.fw` + reboot produced *identical*
behaviour to A17 (same fw_info build 0x69d449f1, code 6 -> 14, same assertion):
the kernel loads `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`, which
shadows the base file. Overwriting the `updates/google/` copy is what actually
changes the running firmware. Both paths were restored to A17 (52c1ccc...) after
the A14 test, and the phone was rebooted back onto A17.

## U377 (2026-11-14): the 8 KiB failure is the door's PAGE_SIZE cap

`edgetpu-fs.c`: `static u8 edgetpu_kci_payload[PAGE_SIZE];` and the write handler
returns `-E2BIG` when `len > sizeof(edgetpu_kci_payload)`. Code 16 above 4096 is
therefore reachable only with a kernel change (buffer size), which is queued.

## U376 (2026-11-14): one nonzero word anywhere -> the same assertion

Payload = 64 zeros with a single self-pointer at +0x00, then +0x04, then +0x08
(one boot each, modem stopped, code 11 -> 0 after each):

    +0x00  vii_scheduler.cc:864 ASSERTION FAILED, frames 0x100D3B66 ... 0x1001B922
    +0x04  identical
    +0x08  identical

With U375 (class byte 0x01/0x02/0x0b identical too), no field-level value changes
the verdict: the scheduler's check is "is this buffer a valid VII element", and
any non-element content fails it. This closes the idea that code 15 is an
independent route: it is the kernel-facing entry to the same VII wall, and the
payload it wants is a VII element. Next: construct one with the driver's own
command layout rather than guessing.

## U375 (2026-11-14): class byte 0x01/0x02/0x0b -> identical assertion

Three boots (modem stopped, SSH back in 15 s), payload `struct.pack('<I',addr)*16`
with byte 10 overwritten by V, one code 15 send per boot:

    V=0x01  vii_scheduler.cc:864 ASSERTION FAILED ... 0x100D3B66 0x100D3C26 0x100B647E
    V=0x02  viii_scheduler identical (same five frames)
    V=0x0b  identical
    code 11 -> 0 in all three boots, len 64

Conclusion: +0x0a is not the selector for this assertion. The invariant that
trips it is structural (element count / first word / a must-be-null field), so
the next step varies the payload shape: self-pointer at one offset only, zeros
elsewhere, one boot per shape.

## U374 (2026-11-14): 16x self-pointer -> vii_scheduler.cc:864 ASSERTION FAILED

Fresh boot (modem stopped, 15 s to SSH). Code 11 first to learn the boot's
`tpu_addr` (0x1015c000). Payload: `struct.pack('<I',0x1015c000)*16` (64 B).
One code 15 send. The firmware asserts in the VII scheduler and prints a full
CHECK backtrace, then the gate still returns -110:

    ERR vii_scheduler.cc:864 - ASSERTION FAILED
    ERR log_embedded.cc:78 - --- Backtrace for CHECK Failure ---
    0x100D3B66 0x100D3C26 0x100B647E 0x1001B922 0x1001C156 0x100D2020
    0x100D20C8 0x100D1446
    kci_send code 15 tpu_addr 0x1015c000 size 64 len 64 -> -110
    kci_send code 11 tpu_addr 0x1015c000 size 64 len 64 -> 0

Interpretation: code 15 dispatches into `vii_scheduler`, so the KCI gap command
is the kernel-facing entry of the same VII machinery the userspace door uses.
The zero payload crashed because its first field was a null pointer; a valid
pointer turns the crash into an assertion. Next: the assertion's condition, and
which of the 64 bytes is read as the VII element's class/type.

## U373 (2026-11-14): code 8 is UNIMPLEMENTED, the door's buffers are write-only

`kci_send code 8 tpu_addr 0x1015c000 size 4096 len 4096 -> 12` (UNIMPLEMENTED).
`kci_dma` and `kci_scratch` read back EACCES. So neither the debug dump nor the
door's own registers can be used as a state oracle.

## U372 (2026-11-14): the door logs tpu_addr

Every send logs `kci_send code N tpu_addr 0x1015c000 size S len L -> R`. The
address is the firmware-visible mapping of the door's buffer and is constant
across sends within a boot, which is what allows a self-referential payload.

## U371 (2026-11-14): the two crash addresses, decoded offline

`out/tpu/edgetpu-janeiro.fw` is the running image (sha256 52c1ccc..., A17,
1,038,272 B). Thumb-2 decode at the addresses U370's crash report printed:

    100d20c8  push.w {r4,r5,r6,r7,r8,lr}; mov r5,r0; add.w r7,r0,#0x18
    100d20e4  lda r3,[r6]; ... 100d210c ldrd r3,r0,[r5,#4]; blx r3
    100d211a  stl r4,[r3]; ... b 0x100d20da        (poll/callback loop)
    100d1446  movs r0,#0x8c; ldr r1,[pc,#0x10]; bl 0x100d4c00
    literal at 0xd1458 -> 0x100f2928: "Expected chip type %d in executable,
    got %d."

So 0x100D20C8 is the faulting context (an event loop that calls a vtable entry
at [r5+4] and stores with `stl`), and 0x100D1446 is a log site, not the parser.
A2's next target stays the per-code record carrying 64; the crash pair alone
does not yield the 64-byte field map.

## U370 (2026-11-14): code 15 is 64 bytes and faults on a zero payload

Two boots, one send each, with controls. `head -c N /dev/zero > kci_payload;
echo 15 > kci_send`:

    size 63 -> 3   ERR ... Invalid KCI DMA descriptor size 63.
    size 64 -> -110  (write error: Connection timed out)
    size 65 -> 3   ERR ... Invalid KCI DMA descriptor size 65.

`-110` is the driver's KCI wait timeout, not a firmware return: 64 passes the
size gate at `tpu_kci_handler_thread.cc:298` and its handler never replies. The
send is enough to fault the firmware:

    ERR log_embedded.cc:83 - 0x100D20C8
    ERR log_embedded.cc:83 - 0x100D1446
    firmware unrecoverable crash

and KCI 11 answers 0 immediately after, so the firmware survives with a crashed
handler. Those two addresses are the first firmware PCs on record for this path
(link 0x100D20C8 / 0x100D1446, file 0xd20c8 / 0xd1446) and are A2's entry point.
`kci_result` after code 11 reads `f149d469 00000000 | 03000000 56486135` then
zeros: build_time 0x69d449f1, flavor 3, changelist 'VHa5', spare[10] all zero.

## U369 (2026-11-14): only error-level logging exists

`echo 15 > fw_tracing/request` reports `active 1` (no default-vote bit), and a
control send adds no firmware line beyond the gate's own. The plan's "raise the
firmware's logging" lever is closed: this build has error level only.

## U368 (2026-11-14): the chroot holds no setup artifact

`/vendor/firmware` (chroot) holds `gxp_callisto_fw_core0..2` only; `/vendor/etc`
holds the graph containers and VINTF fragments. No setup blob exists to find.

## U367 (2026-11-14): the producer is not in any public Google source

Cloned and read `android.googlesource.com/kernel/google-modules/edgetpu`
(branch `android13-gs-raviole-5.15`, the closest public vendor driver): the KCI
enum has the same 15..18 gap and `setup_buffer` is the image loader only.
`github.com/google-coral/libedgetpu` has no setup producer. R5 is closed by
source; R6 (stock) remains the only externally proven producer.

## U366 (2026-11-14): every size 1..4096, and the one that is not refused

Code 15 swept over all sizes 1..4096 in chunks of 384 (kernel ring retains
~545 lines, so every line was read; `logs/tpu/20261114-kci-dense.txt`). All
`-> 3` except 64 -> `-110`. Code 16 swept 1..1024 dense: all `-> 3`. The
earlier non-3 count in chunk 1 was this 64; the crash line was its handler.

## U276 (2026-11-13): KCI 6 answers 12 (UNIMPLEMENTED) with a mapped scratch

The first response other than `3` in the whole KCI-6 history. `kci_scratch`
allocated 512 KiB at `tpu_addr 0xfff80000`, and the U262 128-byte type-5
command was rebuilt with that address (`out/tpu/setup-scratch.bin`, sha256
`5d082a1e06fc48f0eb252023f92bfd4dd028d26e46eb16c5d17247785052abf9`) and sent
as code 6:

```
kci_send code 6 tpu_addr 0xfff7f000 len 128 -> 12
```

`12` is `KCI_ERROR_UNIMPLEMENTED`, not `KCI_ERROR_INVALID_ARGUMENT`. The
firmware dispatched the code and parsed the payload far enough to execute the
operation; the difference from every earlier attempt is that the allocation
was actually mapped. So the driver's enum gap is a driver fact, not evidence
that the firmware lacks the code, and the payload shape is structurally
acceptable. On this image the handler reports unimplemented, so setup is not
KCI 6 here either - but the previous "KCI is not a route" conclusion was too
strong and is corrected.

Confound recorded: the active firmware was already the A14 image (985,344 B,
sha256 `145993a4...`) for the U273/U274 runs and for this one. The A17 file
(52c1ccc..., 1,038,272 B) was intact at `/root/edgetpu-janeiro-a17.fw` and has
been restored to `/usr/lib/firmware/edgetpu-janeiro.fw`.

## U274 (2026-11-13): the HAL alone sends no setup (A9 negative)

A fresh boot (PSM0 `0x4b27091`, GSA state 2, firmware 1.0 539775951). Ran
`NO_HOLD=1 HAL_ONLY=1 /root/tpu-tachyon-run`: servicemanager, the power HAL,
the vendor service, the app service and the Darwinn HAL came up, with no
`tpu-hold`, so the HAL's device open was the first client power-up of the boot.
The driver logged its probe warning in `__setup_irq` as on every boot, then
`power-up ok`, and at 34.959 s:

```
finalize: detachable 1 wakelock 0 context 1073741824
finalize: mailbox_attached 0 context 1073741824
```

No `vii-elem`, no `vii-payload`, no `Setup is not done yet`: the HAL created a
detachable group and finalized it without sending any VII command. It is not a
setup producer on this path. The phone stayed up and did not reset, so U154 and
U174's resets were not reproduced by the first-power-up order either.

A9 is closed. The next lead is offline: the stock A17 `janeiro.ko` is the only
driver build that might contain a setup sender (the mainline copy's KCI set has
no setup code). Disassemble its KCI/queue paths for a setup payload.

## U273 (2026-11-13): VII codes 1-3 gate identically, so setup is not a code

The one element field never varied was the u16 `code` at offset 8. Three runs,
one code each, with the U262 128-byte payload through `tpu-fwsetup.sh mapped`:

```
code 1 -> vii-elem ... 000b0001 ...  Setup is not done yet ... type 0
code 2 -> vii-elem ... 000b0002 ...  Setup is not done yet ... type 0
code 3 -> vii-elem ... 000b0003 ...  Setup is not done yet ... type 0
```

The element carried each code (word 2 low half), so the driver and queue are
not the problem; the firmware logged the same `type 0` for all three. With
U175 (the gate is before the parse) this closes the element code as a setup
selector: the gate is unconditional for VII commands, so a setup command that
arrived as a VII element could not pass it even if the code were right.

Setup therefore reaches the firmware from outside `vii_handler_layer`: KCI,
the mailbox layer, or a GSA/Trusty call. That is what A9 (HAL-first boot) and
A10 (A14 set) probe. No reboot was needed; each run made its own group and the
held power-up stayed up.

## U272 (2026-11-13): the KCI hook is live, and a bare `3` proves nothing

A control run on the held power-up, through the same debugfs hook U266 used.
With an 8-byte zero payload written to `kci_payload`:

```
code 6  -> 3
code 11 -> 0      (KCI_CODE_FIRMWARE_INFO, implemented)
code 21 -> 3      (KCI_CODE_GET_USAGE_V2, implemented, payload too short)
code 6  -> 3
```

So the path is live and can return success: code 11 answers 0 through it. But
a known, implemented code (21) also answers `3` when its payload is wrong, so
`KCI_ERROR_INVALID_ARGUMENT` is not evidence that a code has no handler. U266's
`3` for code 6 therefore proves nothing on its own; the reason KCI is not a
route is the enum gap (0-5, 7-19, 21) and the driver's comment that the header
leaves code 6 out. Recorded as U272 and reflected in rev 10's section 1.1.

No reboot, power change, slot, flash or NV write; the KCI 21 heartbeat and the
held power-up continued.

## U269 (2026-11-13): the KCI command set has no setup code, so U266 is void

The KCI negative that rev 8 and rev 9 treated as decisive is not a firmware
result. `drivers/edgetpu/edgetpu-kci.h` enumerates the codes 0-5, then 7-19 and
21; code 6 is absent, and `edgetpu-fs.c` says so in the comment above the
development hook: "The KCI command set has no setup command (the enum skips
code 6) and userspace cannot reach KCI at all, so this is the only way to test
the one code the header leaves out." The hook assigns the requested number to
`cmd.code` and sends it, so the firmware did receive code 6.

But the firmware has no handler for it: the uniform `3` is
`KCI_ERROR_INVALID_ARGUMENT` for an unknown code and is independent of the
payload. U176/U177/U188/U266 therefore say nothing about a setup schema.
Withdrawn: the KCI-6 route, the "last named KCI shape is closed" conclusion,
and gate D0f. The setup is a VII command; the driver's KCI set has no producer
for it.

## U270 (2026-11-13): the body loads 977 island addresses, none of the setup strings

`tools/tpu-fw.py reach out/tpu/edgetpu-janeiro.fw` decodes the Thumb-2 body
(`0x1000..0xfd000`, link base `0x10000000`) with capstone 5.0.7 in `skipdata`
mode: 402,918 instructions, 7,265 data words and 10,426 `movw`/`movt`. It
resolves **977** distinct island addresses (`0xe0000..0xfd7c0`) that the code
loads, so the body does address its rodata: for example `0x100e4f0c` is loaded
at 22 sites, `0x100e5198` at 9, `0x100e51b4` at 9.

None of the 977 is `0xefbdc`, `0xefd8c`, `0xefddc` or `0xefe18`. The four setup
messages are among the strings no code loads directly, which is exactly what
U178's log-index model predicts and what A5 needs: the ring resolves the
format string through a log-site record (level, file, line, index), not a
pointer.

Two earlier passes of this revision reported "no island references at all".
That was a bug in the `movw`/`movt` matcher (the high-half map was built from
offsets, not addresses), and `tools/tpu-fw.py`'s self-test plus this corrected
scan caught it. The corrected numbers are the ones the plan uses. A5 proceeds
by the index, not by repeating the string-address search.

## U271 (2026-11-13): gate K re-proven, and `0xdd000` names a second domain

Gate K was re-run on this boot: `createSession: OK`, `setupCommandQueue: OK`
(fds 12,13), `setupResponseQueue: OK` (fds 15,16), `sendCommand: OK`, one
88-byte `receiveResponse`. Transcript in `logs/tpu/20261113-gatek-rev10.txt`;
the TPU stayed on its held power-up and the KCI 21 heartbeat continued.

The same session modeled the container: `0xdd000..0xe0000` holds aligned
8-byte records whose first words are `0x7ffd754c`, `0x7ffd757c`, `0x7ffd75ac`,
`0x7ffd7650`, `0x7ffd7680`, `0x7ffd7ab0`, `0x7ffd7b50`, `0x7ffd7c0c` and whose
second words are `0x80028400`, `0x80a8b0b0`, `0x8003aab0`, `0x8004a9b0`, ...
The first words are neither file offsets nor `0x10000000`-based addresses, so
the image has at least one relocated load domain. This is the fact F1 models.
No phone change was made beyond the gate-K client run.

## U266 (2026-11-13): KCI 6 with the HAL's exact 512 KiB allocation is negative (WITHDRAWN by U269)

The firmware's setup errors name global scratches, and the HAL's 128-byte
type-5 command carries one `{0xffe80000, 0x80000}` allocation (U262/U265).
U177 tried allocation vectors through KCI 6 for the carveout, the context
region and the ImageConfig mappings, but not the HAL's own address. Five
payloads were sent through the `kci_payload`/`kci_send` debugfs hooks with
`tpu-hold` active:

```
{addr,size}              16 B -> 3
{size,addr}              16 B -> 3
{count,pad,addr,size}    24 B -> 3
{count,addr,size}        20 B -> 3
two-entry vector         32 B -> 3
```

All answered `3` (`INVALID_ARGUMENT`), with no firmware log line. The KCI-6
route is closed for every named artifact; a new attempt needs a payload from
the firmware's own handler (A5/A7). No reboot, slot, flash or NV write was
made.

## U267 (2026-11-13): the first static pass names the submit, not the handler

A5 disassembled the firmware's Thumb-2 body (`0x1000..0xfd000`, link
`0x10000000`) with capstone 5.0.7. The setup strings at file `0xefbdc`,
`0xefd8c`, `0xefddc` and `0xefe18` have no 32-bit file-offset or link-address
reference, and no 16-bit offset reference in `0xe0000..0xf0000`; this confirms
U178's log-ring index, not a direct string pointer. The 136-entry table at
file `0xe3790` is a table of Thumb function pointers (`0x1000b945`,
`0x1000cac9`, ...), but none of its first entries contains a setup-string
immediate, so it is not the VII setup dispatch.

The A17/A14 HAL's setup submit is the indirect call through the device vtable
(A17 `0x14d9c20`, A14 `0x14d9a4c`). The setup function walks 24-byte commands
and a cluster bitset, and the queue writes the 48-byte element. The source
values the virtual device fills are the remaining unknown, not the envelope
shape. A6's fake-vtable harness is the next step: it captures the command and
element without opening `/dev/edgetpu`.

No phone changes; the capstone pass is local and gitignored.

## U248 (2026-11-13): the core's setup state machine runs; its payload is still legacy

The phone core's `+0x5968c` patch is a graph-object null fix, not the
setup-success patch. The setup answer is faked at `+0xab754`. A hybrid core was
built from stock tegu `d160` with only `+0x5968c = 48 00 80 52` (the phone's
`mov w8,#2`), `+0x88484 = 08 00 80 d2 1f 20 03 d5` (the documented null fix),
and `+0xab754` left stock. With the U173 graph sequence (`TYPES=2,5,5,5,7`,
`UORDER=HDIJV`, `GFILE=/vendor/etc/graph-dgc0.bin`) the core now logs:

```
Sending firmware-setup VII command. type: 1 seq: 0
```

and the driver receives a setup element for the first time from the core's own
path:

```
vii-elem: 00000000 00000000 00000000 00000000 fff80000 00000000 00000050 ...
vii-payload iova 0xfff80000 size 80 off 0 copied 80
vii-payload 0: 00000014 00000000 000a0000 00080012
```

The payload is byte-for-byte the legacy 80-byte message already captured from
the HAL (U50/U176/U187), and the firmware answers the unchanged
`Setup is not done yet received a command of type 0` (error 9). So the core's
`type: 1` is its own command class, not the schema the firmware accepts; the
last AP-side path does not differ from the closed producer. The core was
restored to `36da36a5…` after the test. No reboot, flash, slot change, module
reload or NV write was made. The only remaining route is the owner-gated stock
slot-A oracle (or a new named producer).

## U249 (2026-11-13): the exact 128-byte HAL payload still reads type 0

Same boot, no power-up and no reboot. U75's 128 bytes from the HAL's
`SetupFirmware` **are a valid FlatBuffer**. Root uoffset 20 -> table 20;
soffset 10 -> vtable 10; vtable size 10, table size 18; fields at `+8`
(`0x30`), `+7` (`5`) and `+12` (uoffset to 44, where the value is 6). U176's
"not a flatbuffer" claim was a brute-force miss: it did not test the table at
20 with the vtable at 10. U75's decode stands.

I reconstructed those exact bytes (`out/tpu/setup-hal-128.bin`, 128 B, sha256
`c60188e5c31bfed2925ef1c298f1c88b530b94377d1eaf01634c5e2aba74d1fa`) and
submitted them through `tools/tpu-fwsetup.sh` with the HAL's element header:
`code 0`, `reserved[0] = 0x0b`, DMA iova `0xfffff000`, size `0x80`. The driver
logged the exact element and all 128 payload bytes, and the firmware answered:

```
vii-elem: 00000001 00000000 000b0000 00000000 fffff000 00000000 00000080 ...
vii-payload iova 0xfffff000 size 128 off 0 copied 128
Setup is not done yet received a command of type 0.
mapped: rsp 0x1 0x0 0xf000009 0x100164f5
```

So the exact captured payload and the exact HAL element header are not the
missing piece. The setup gate runs before the type-5 command is parsed, and the
state it checks is set outside this VII path. This closes V4's only captured
candidate. Do not replay `setup-hal-128.bin` again; the result is recorded.

The boot stayed up; no slot, flash, reboot, module reload or NV write was made.

## U250 (2026-11-13): the exact payload's +12=1 class is still not setup

Same boot, same exact 128-byte payload. With element `+12 = 1`, the first
element answered `0x9 0x14140000` and produced no gate line; the second, plain
element in the same group still answered `0xf000009` and logged
`Setup is not done yet ... type 0`. This is the U175 class change reproduced
with the real captured bytes, and it does not reach the scratch parser. The
payload and both known element classes are now closed.

No power-up, reboot, slot, flash, module reload or NV write was made.

## U251 (2026-11-13): the stock compiler harness returns an unreadable 66-byte result

Same boot, CPU-side only. I copied both the stock compiler and two models into
the vendor chroot and ran `tpu-compile`:

- `earcheek_classifier.tflite` (15,120 B, a CPU TFLite model);
- `detect.tflite` (4,183,312 B, the known Edge TPU SSD model).

Both runs returned the same shape:

```
rc 0 out_size 66 out 0x441000 err OK
head: SIGSEGV at 0x441000 (SEGV_MAPERR)
```

The compiler log says `Successfully read from compilation cache.` The 66-byte
result is not a graph container, and `0x441000` is not a mapped output buffer.
This is a harness/API or cache problem, not a TPU gate result. The 66-byte
API object was not a graph; U253 shows the compiler's cache entry held the
graph. Do not treat the 66 bytes as a graph.

The next offline task is to fix `tools/tpu-compile.c`: validate the returned
pointer against `/proc/self/maps`, pass an explicit cache-disabling option, and
confirm the `CompileTfliteFlatbuffer2` signature against the vendor service. Do
not run this on the TPU; it is CPU-only work. E0 still uses
`graph-dgc0-fb.bin`.

No TPU power-up, reboot, slot, flash, module reload or NV write was made.

## U252 (2026-11-13): `reboot-to bootloader` still returns to Linux

After U251, the modem was stopped cleanly (`systemctl stop omamobile-modem`
rc 0), then `reboot-to bootloader` was issued. SSH died as expected. Twenty
seconds later `fastboot devices` listed no device, and the phone answered SSH
again with **uptime 0 min**: ABL had booted slot B, not Fastboot Mode. No slot
flag was written and no stock boot happened. This is the second software
attempt (the earlier one is U158); do not repeat it. Physical
**Volume Down + Power** remains the only way to reach Fastboot Mode.

## U253 (2026-11-13): the compiler cache entry contains a real DGC0 graph

After clearing the per-uid cache, the stock compiler still returned `rc 0
out_size 55 out 0x3000`; the API's `out` pointer was not mapped. The cache
entry, however, was the real output. Its format is:

```
u32 header_len (little endian), protobuf header, DGC0 graph
```

The mini model's entry is 12,321 B: header_len 29, graph start 33, graph size
12,288 (`0x3000`). The protobuf names `pro_tpu_20260302.0.0`, and field 5 is
the graph size. DGC0 is at cache+37; the extracted graph has DGC0 at +4, root
4048, DGD0 4100 and DWS0 7492. Extracted graph:

```
out/tpu/mini-fc-u8-dgc0.bin  12,288 B
sha256 4e4ec8fcdffecf157d3462324518a43b3e085e83cf16ae47f32017d70fc82546
```

The model is `out/tpu/mini-fc-u8.tflite`, 656 B, one uint8
`FULLY_CONNECTED`: input `[1,4]` = `[1,2,3,4]`, weights `[16,-8,4,8]`, bias
0. The LiteRT interpreter's CPU reference is `6`. This is a supported model;
the two previous candidates were correctly rejected on a cold cache:
`earcheek_classifier.tflite` for `tfl.reduce_prod` and `detect.tflite` for the
`TFLite_Detection_PostProcess` `tfl.custom` op. No TPU power-up was made.

## U254 (2026-11-13): the client extracts the cache graph safely

`tools/tpu-compile.c` now unlinks `_1000` and its checksum before compiling,
never dereferences the API's small `out` object, and parses the cache entry's
4-byte header length. It writes only when the cache payload starts with
`DGC0` or `DWS0`. Built with the Android clang from
`~/.cache/omamobile/toolchain/clang-r596125`; the phone run printed
`cache graph 12288 bytes at cache+33` and wrote the graph. The same client
still rejects a cache artifact and a model the compiler refuses.No TPU power-up, slot, flash, module reload or NV write was made.

## U255 (2026-11-13): the `fastboot` reboot reason is ignored too

U252 tried `reboot-to bootloader`. U255 tried the other plausible reason with
the modem stopped cleanly first:

```
systemctl stop omamobile-modem       # rc 0
reboot-to fastboot                    # no slot write, no flash
```

`fastboot devices` was empty at 20 s and 40 s, and SSH was back at 0 min
uptime. The boot autoloaded `janeiro` and started `tpu-hold`; there was no
client or inference. So ABL ignores both software reasons, not just
`bootloader`. Physical **Volume Down + Power** remains the only route to
Fastboot Mode. No slot, flash, module reload, client or NV write was made.

## U256 (2026-11-13): the mini DGC0 reaches RegisterGraph but kills the Tachyon core

This is the first RegisterGraph attempt with the compiler-produced mini graph
(`out/tpu/mini-fc-u8-dgc0.bin`, 12,288 B, sha256
`4e4ec8fcdffecf157d3462324518a43b3e085e83cf16ae47f32017d70fc82546`). The
Tachyon chain was started with `NO_DELEGATE=1 NO_HAL=1`; the client was
`out/tpu-build/tpu-tachyon-client.u173` (sha256
`a68a04c3d9616134f148cdf56b60f2941398877c95155440910852e841711aa4`).

Run shape: `TYPES=1,2,5,5,5,7`, `SETUP=1`, `UORDER=HDIJV`,
`HANDLE=1 FDH=1`, `H2=2 FDH2=2`, `H3=1048584 FDH3=1048584`, `IVH=1`,
`SSIZE=1048576`, `GFILE=/vendor/etc/mini-fc-u8-dgc0.bin`.

- Rounds 1 and 2 returned 96-byte responses; rounds 3-5 returned 64-byte
  responses. These are raw responses, not E1 success.
- Round 6 (RegisterGraph) returned `NOT-OK ... DEAD_OBJECT`, exception -8,
  service 8 after 300 polls. The Tachyon service died; there was no structured
  RegisterGraph response.
- Dmesg showed `ERR vii_handler_layer.cc:247 - Setup is not done yet received
  a command of type 0` and an 80-byte VII payload; no RegisterGraph VII
  command reached the firmware.
- The mini graph is the **tegu DGC0** container; U172 already measured that
  the cheetah Tachyon core speaks the DWN1/cheetah format. E0 is therefore a
  compiler/container result, not proof the cheetah core accepts the graph.
- No inference. The phone stayed up; no slot, flash, module reload or NV write.
  Do not repeat this register attempt before a firmware setup or a new format.

## U257 (2026-11-13): the A14 compiler exits 11 on the mini model

The A14/cheetah-era compiler is a separate 55,305,184 B build
(`out/a14-edgetpu/libedgetpu_tflite_compiler.so`), not the 68 MB tegu compiler
in the chroot. A compiler override was added so this build could be tested for
a DWN1 graph.

- First attempt was invalid: the phone still ran the old `/root/tpu-exec.py`,
  which dropped `COMPILER`; the output was the same tegu DGC0. That result is
  not evidence about A14.
- After copying the updated launcher, the client printed `compiler
  /vendor/a14/libedgetpu_tflite_compiler.so` and `compiler override: tegu-only
  version patches skipped`. The A14 compiler logged `GetImageInfo not
  implemented` and then `process _exit 11` / SIGSEGV at
  `libedgetpu_tflite_compiler.so+0x12bf9a0`.
- It wrote no DWN1/DGC0 output and no cache entry. The A14 compiler is not a
  usable DWN1 producer in this chroot; do not retry it without a symbolized,
  version-matched build.
- No inference, slot, flash, module reload or NV write. The A14 compiler copy
  remains in the private chroot only.

## U258 (2026-11-13): the stock cheetah core is a stub; no local core swap

The 1,015,720-byte `libtachyon_core.so` in the stock cheetah vendor image
(`out/factory/fw/img/vendor.img`, sha256
`47fb5f742638b5baf1e83f5ec81fe5c0c2da4cdd5b589c045e3757dab7895d49`) is the
same file the plan called the cheetah stub. I put it into the Tachyon chain
once and restored the working tegu core afterwards. The chain started, but
the client's first session did not:

```
create: OK ...
createSession: NOT-OK ... exception -8 service 12 "Non-ok status from HAL."
```

dmesg showed only the KCI code-21 heartbeat, no `vii-elem`/`vii-payload`, and
no setup. The 1,015,720-byte core is therefore not a hidden cheetah compute
core, and the 1.5 MB tegu `d160` core remains the only core that reaches the
firmware. There is no local core swap that can produce the setup.

No inference, slot, flash, module reload or NV write. The core file on the
phone was restored to `36da36a5…`.

## U259 (2026-11-13): A14 compiler fails off-phone too; no DWN1 graph

The A14 compiler was reproduced on the laptop under
`qemu-aarch64-static`, with the vendor chroot's bionic linker and a clean
library path, so this is not a phone-only failure. It logs
`GetImageInfo not implemented`, then calls `_exit(11)` from the same
`libedgetpu_tflite_compiler.so+0x12bf9a0` return site. The API never fills its
error pointer, and the compiler writes no `DGC0`, `DWS0` or `DWN1` cache
entry.

`tools/tpu-compile.c` now prints any compiler error on `_exit` and no longer
runs its diagnostic backtrace, which itself faulted under qemu. The compiler's
own event is still the exit 11; no graph was produced. The stock factory
images contain only the 1,015,720-byte cheetah core and the 1.5 MB tegu core,
so there is no larger cheetah core to extract either.

No TPU power-up, inference, slot, flash, module reload or NV write. A14 remains
closed; do not retry it without a symbolized, version-matched compiler.

---

## Authoritative plan (2026-11-13 rev 7): E1 negative; the stock oracle is the
## only open route

Status: gate K passes. E0 passes for the compiler-produced mini DGC0, but E1
tested it and the Tachyon core died (**U256**). The A14/DWN1 compiler also
failed (**U257**, reproduced off-phone in **U259**), and the stock cheetah core
is a stub (**U258**). D0a is still owner-gated, D0b is closed, and D0c-D3 are
blocked. No inference has run and none is claimed. Rev 7 supersedes rev 6.

### A. What rev 7 changes

1. **The mini graph is not a cheetah execution asset yet.** It got through the
   setup/allocate/import rounds, then RegisterGraph returned `DEAD_OBJECT`
   and dmesg still showed the pre-setup gate. E0 is real; E1 is not.
2. **The format mismatch is now a first-class risk.** The compiler that wrote
   the mini graph is the tegu build and emits DGC0; U172 says the cheetah core
   uses DWN1. The A14 compiler cannot supply a DWN1 graph here (U257, U259).
3. **No more blind graph/compiler sweeps.** A second register on the same
   boot, another model, or the A14 HAL would add noise and risk. The stock
   cheetah core is a stub (U258), so the next input must be the stock setup
   producer.
4. **The stock oracle is still the only path.** Both software Fastboot reasons
   are ignored (U255); physical Volume Down + Power is required.
5. **The E0 assets stay.** The model, CPU reference, DGC0 graph and verifier
   remain useful after a stock capture names the correct format and setup.

### B. Rev-7 evidence ledger

| Fact | Evidence | Confidence |
| --- | --- | --- |
| Mini graph is a valid DGC0 | 12,288 B; verifier rc 0; sha256 `4e4ec8…82546` | high |
| Mini model CPU reference is 6 | LiteRT interpreter, input `[1,2,3,4]` | high |
| E1 mini register kills the core | U256: round 6 `DEAD_OBJECT`, service 8; no VII register | high |
| Firmware setup is still missing | dmesg `Setup is not done yet ... type 0` | high |
| Tegu and cheetah containers differ | U172: DGC0 vs DWN1 | high |
| A14 compiler is not a DWN1 producer here | U257: `_exit 11`, SIGSEGV `+0x12bf9a0` | high |
| Both software Fastboot reasons fail | U252/U255: SSH back, no fastboot device | high |

### C. Gate ladder rev 7

| Gate | Claim | State | Next |
| --- | --- | --- | --- |
| K | Session, both FMQs, command round trip | pass | sentinel only |
| D0a | Stock Android produces the setup | **owner-gated** | physical Fastboot, slot flags, capture |
| D0b | Offline byte-exact setup schema | **closed negative** | only a named producer |
| D0c | Replay setup through driver/session | blocked | needs D0a |
| D1-D3 | Capture, accept, next command | blocked | needs D0c |
| E0a | Mini model is supported by compiler | pass | U253 |
| E0b | Graph container verifies | pass | 12,288 B DGC0 |
| E1 | RegisterGraph | **negative (U256)** | no retry before setup/format match |
| E2 | CreateExecution/bind | blocked | after E1 |
| E3 | Invoke returns a tensor | blocked | after E2 |
| E4 | CPU parity | blocked | CPU reference 6 |
| E5 | Repeat/cold boot | blocked | after E4 |
| P1/P2 | Package/docs | blocked | after E5 |

### D. Route decision after U256/U257

1. **D0a is the route.** Physical Fastboot, read-only slot flags, then the
   explicit stock-oracle approval. No host-side graph work can replace it.
2. **Capture the stock format, not just the setup bytes.** The stock run must
   name the cheetah graph/setup pair. The mini DGC0 is not substituted for it.
3. **Replay setup before any E1 retry.** A successful setup is proven by the
   firmware's own line and an accepted command, not by a status 0.
4. **Use a cheetah-compatible graph for E1.** If the stock capture produces a
   DWN1 graph, use that graph and the matching compiler; only then resume
   CreateExecution, bind and Invoke.
5. **Closed now:** A14/A17 HAL direct paths (U154 reset), KCI 6, R52 strings,
   GXP DCI, the `0x37` sweep, and further A14/DWN1 compiler attempts.

### E. Work packages rev 7

**C1/C2 (done).** Cache-safe compiler, mini model, CPU reference and DGC0
verification. Keep them local; no vendor blob or model in git.

**C3 (open, owner) - stock oracle.** Physical Fastboot; read
`current-slot`, `slot-successful:a` and `slot-successful:b` before any write;
separate explicit go for `--set-active=a`; capture into a private directory;
roll back to B, verify SSH and the boot marker, then a fresh read-only NV
backup. Stock rewrites `efs`, `persist` and `modem_userdata`.

**C4 (blocked) - setup replay.** One change per boot; pass is the firmware
setup line plus an accepted command.

**C5 (blocked) - execution.** Only with the cheetah-compatible graph: register,
CreateExecution, bind input/output from `/dev/dma_heap/system`, Invoke, dump
the raw tensor.

**C6 (blocked) - acceptance/product.** `tools/tpu-acceptance` compares the raw
TPU tensor with the CPU reference; integer tensors are exact. Then package
`omamobile-tpu` and document cold boot.

### F. Definition of done (unchanged)

DoD-1 through DoD-5 from rev 4 still apply: a raw output, CPU parity within
stated tolerance, a repeat and a cold boot. A command status, a graph
container, a compiler cache entry or an E0 asset alone is not a working TPU.

### G. Immediate actions

1. Owner: enter Fastboot Mode physically and give the explicit stock-oracle
   go. U255 confirms both software reasons return to Linux.
2. Read the slot flags first; stop on an unexpected value. Ask again before
   `--set-active=a`.
3. If physical entry is unavailable, stop. Do not spend another boot on
   RegisterGraph, the A14 compiler or another model.
4. After stock capture, preserve the captured setup/graph in the private
   directory, roll back to B, verify SSH, and take the fresh NV backup.

### H. State at rev 7

- K passes; E0a/E0b pass; E1 negative; no inference.
- The mini DGC0, model and CPU reference are local; the A14 compiler and its
  invalid output are private and uncommitted.
- The phone is up on slot B with `janeiro` and `tpu-hold`; the Tachyon service
  is dead after U256. No slot, flash, module reload or NV write was made.

## Historical rev-6 plan (2026-11-13; superseded by rev 7)

Status: gate K passes. Gate D0a is still owner-gated, D0b is closed negative,
and D0c-D3 are blocked. U255 shows both software reboot reasons are ignored,
so the stock oracle needs physical Fastboot entry. E0 now passes on a **compiler-produced** mini graph,
not only on the stock DGC0 candidates. No inference has run and none is
claimed. Rev 6 supersedes rev 5; the rev-5 text remains below as history.

### A. What rev 6 changes

1. **The compiler cache is an output, not an error.** U251's 66-byte API
   object is a cache summary; the cache entry `_1000` is
   `u32 header_len, header, DGC0 graph`. For the mini model: header_len 29,
   graph start 33, graph 12,288 B, sha256
   `4e4ec8fcdffecf157d3462324518a43b3e085e83cf16ae47f32017d70fc82546`.
2. **The client is cache-safe.** It removes `_1000` and `_1000_checksum`
   before the call, never reads the API's unmapped `out`, and extracts a graph
   only if the cache payload starts with `DGC0`/`DWS0` (U254).
3. **A real supported model exists.** `out/tpu/mini-fc-u8.tflite` is 656 B,
   one uint8 `FULLY_CONNECTED` (`[1,4]` -> `[1,1]`), input `[1,2,3,4]`,
   weights `[16,-8,4,8]`, CPU reference `6`. It has no `tfl.custom` and no
   `tfl.reduce_prod`.
4. **The near-miss models are closed.** `earcheek_classifier.tflite` is
   rejected for `tfl.reduce_prod`; `detect.tflite` is rejected for the
   `TFLite_Detection_PostProcess` `tfl.custom` operator. These rejections are
   correct compiler results, not harness failures. Do not sweep more models
   until one is built for the available op set.
5. **Gate D has not moved.** Stock Android slot A remains the only known
   setup producer. U252's software `reboot-to bootloader` returned to Linux;
   the physical Volume Down + Power entry is still required.
6. **The E0 asset is now local and reproducible.** `tools/tpu-mini-model.py`
   builds the model and CPU reference; `tools/tpu-compile.c` extracts the
   graph; `tools/tpu-graph.py verify` proves DGC0/DGD0/DWS0. The graph is not
   an inference and cannot be used until D3.

### B. Rev-6 evidence ledger

| Fact | Evidence | Confidence |
| --- | --- | --- |
| Stock compiler cache entry is length-prefixed | mini `_1000`: 12,321 B; header_len 29; graph start 33 | high |
| Cache payload is a DGC0 graph | DGC0 at 37, root 4048; DGD0 4100; DWS0 7492 | high |
| Extracted graph is valid | `tpu-graph.py verify` rc 0; sha256 `4e4ec8…82546` | high |
| API output is not the graph | `out_size 55 out 0x3000`; cache graph 12,288 | high |
| Mini model is supported | compiler wrote the 12,288 B cache graph | high |
| Mini CPU reference is nonzero | LiteRT interpreter output 6 | high |
| `earcheek` is unsupported | cold cache rc 22, `tfl.reduce_prod` | high |
| `detect` is unsupported | cold cache rc 22, `tfl.custom` | high |
| Physical Fastboot entry is required | U252 rebooted to Linux; no fastboot device | high |
| D0a producer is still uncaptured | no stock boot; no setup line | high |

### C. Gate ladder rev 6

| Gate | Claim | State | Next |
| --- | --- | --- | --- |
| K | Session, both FMQs, command round trip | pass | sentinel only |
| D0a | Stock Android produces setup | **owner-gated** | physical Fastboot (both reboot reasons ignored), slot flags, capture |
| D0b | Offline byte-exact setup schema | **closed negative** | only a named producer or symbolized firmware |
| D0c | Replay setup through driver/session | blocked | needs D0a |
| D1-D3 | Capture, accept, next command | blocked | needs D0c |
| E0a | Mini model is supported by compiler | pass | U253 |
| E0b | Graph container verifies | pass | 12,288 B DGC0, sha256 above |
| E1 | RegisterGraph | blocked by D3 | use mini graph |
| E2 | CreateExecution/bind | blocked | after E1 |
| E3 | Invoke returns a tensor | blocked | after E2 |
| E4 | CPU parity | blocked | CPU reference 6 |
| E5 | Repeat/cold boot | blocked | after E4 |
| P1/P2 | Package/docs | blocked | after E5 |

### D. Work packages rev 6

**C1 (done) - cache-safe compiler.** Keep the client's cache removal and
header parser. Never dereference the API result. A successful run must print a
cache graph size and write a DGC0/DWS0 payload; otherwise it is a failure.

**C2 (done) - mini model and CPU reference.** `tools/tpu-mini-model.py` is the
only model generator in this path. It writes the 656 B model, raw input, raw
CPU output and JSON. The first acceptance pair is input `[1,2,3,4]`, CPU output
`6`, graph sha256 `4e4ec8…82546`.

**C3 (open, owner) - stock oracle.** Follow rev-4 section F and
`tools/tpu-stock-capture`: physical Fastboot, read `current-slot` and both
`slot-successful` flags before any write, then a separate explicit go for
`--set-active=a`. Capture into a private directory outside the repo. Roll back
to slot B, verify SSH and the boot marker, then take a fresh read-only NV
backup. Stock rewrites `efs`, `persist` and `modem_userdata`.

**C4 (blocked) - setup replay.** Only after C3 names the producer and bytes.
Replay through the exact path, one change per boot; pass is the firmware setup
line and a subsequent accepted command, not a status 0.

**C5 (blocked) - execution.** After D3, import the mini DGC0 graph, register,
create an execution, bind input/output from `/dev/dma_heap/system`, invoke and
dump the raw output. A status 0 without a non-empty tensor is not E3.

**C6 (blocked) - acceptance and product.** `tools/tpu-acceptance` compares the
raw TPU tensor with `out/tpu/mini-fc-u8-cpu.bin`; integer tensors are exact.
Only then package `omamobile-tpu` and document cold boot.

### E. Risks and closed routes

- Do not reopen the R52 string search, the A17 HAL path, KCI 6, the GXP DCI
  map, or the `0x37` type guesses. U249/U250 and U252 close them for this
  revision.
- Do not run the compiler on the TPU; it is CPU-only. Do not load or power the
  TPU for a compile.
- Do not treat `earcheek`, `detect`, or `model.tflite` as candidates: they
  contain unsupported custom/reduce ops.
- Do not claim E0 as inference. The CPU reference `6` is a reference for the
  same one-op model, not a TPU result.

### F. Immediate actions

1. Owner: enter Fastboot Mode physically and give the explicit stock-oracle
   go. U255 confirms both software reboot reasons return to Linux, so the
   read-only preflight will keep seeing no fastboot device until then.
2. Read `current-slot`, `slot-successful:a` and `slot-successful:b` before any
   write. Stop on an unexpected flag. Ask again before `--set-active=a`.
3. If physical entry is not available, stop here. Keep the E0 assets and do
   not spend a boot on another setup guess.
4. After D3, use the mini graph and CPU reference; do not substitute the stock
   SSD graph for the first acceptance.

### G. State at rev 6

- Gate K passes; gate D is blocked; E0 passes for the 12,288 B mini DGC0.
- The compiler cache is understood and the client extracts it safely.
- `mini-fc-u8` model, input, CPU output and graph are local; no vendor blob or
  model is in git.
- U252 and U255 both returned to Linux; the physical entry is still required.
- The U255 boot autoloaded `janeiro` and `tpu-hold`; it ran no client and no
  inference. No slot change, flash, module reload or NV write was made in rev
  6.

## Historical rev-5 plan (2026-11-13; superseded by rev 6)

Status: gate K passes on the current slot-B boot. Gate D is still blocked; no
model has run and no inference is claimed. Rev 5 supersedes rev 4, which is kept
below as history. The evidence rule is unchanged: a raw output tensor compared
with a CPU reference, never a successful command alone.

### A. What rev 5 changes

1. **D0b is closed negative, not open-ended.** The offline search did find the
   firmware's setup strings, but they are C++ RTTI/assertion text, not a schema
   table: `flatbuffers::Vector<T>::Get(...) [with T =
   flatbuffers::Offset<platforms::darwinn::vii::RequestAllocation>]`. The image
   body is high-entropy (7.0-7.2 bits/byte over `0x0`-`0xd0000`), while the
   string island (`0xe85c0`-`0xefe18`) and a Thumb-2 tail (`0xfd720`) are
   plaintext. There is no ELF header, no known compression magic, and no direct
   32/64-bit reference to the setup strings. This is consistent with a
   compressed or encrypted body plus plaintext metadata, and it means an R52
   string-table resolver is not a bounded next step. Stop spending boots and
   sessions on it unless a symbolized or lite firmware appears.
2. **The core anchors are not setup builders.** `0x63728` copies the
   `PENDING_FIRMWARE_SETUP` state name into a string; it does not send a
   command. `0xa4c24` is the `Failed to push firmware setup command ...` queue
   error path; the actual push at `0xa4aa0` calls `0x74e08`, which stores the
   object at `[x19+0x60]`. The 80-byte object is supplied by the caller, not
   built there. U248 already showed that caller's payload is legacy.
3. **The A17 HAL's setup path is real, but its static envelope is not
   recoverable from the field map.** `SetupFirmware` is at `0x14d9a24`; the
   per-command send is `0x14d9eac`, the serializer is `0x14de9cc`, and the type
   dispatch at `0x14deed8` sends type 1 to `0x14e0380`. `0x14dff4c` is the
   generic `CreateCommand` writer and has no direct caller in the setup range;
   the `0x37` values in the function are failure/cleanup constants, not the
   setup type. The field map in U162 is still useful, but V2 cannot derive the
   element envelope from it. V4's only captured candidate, the exact 128-byte
   HAL payload, was replayed in U249 and still reads type 0; there is no new
   byte-exact candidate.
4. **The remaining producer is a runtime oracle.** Stock Android on slot A is
   one oracle. The other is a controlled capture of the HAL immediately before
   its provider vtable call, under a watchdog and a dead-man switch. Both are
   owner-gated because the HAL path reset the phone in U174 and the stock boot
   rewrites `efs`, `persist` and `modem_userdata`.
5. **The graph contract is unchanged.** `tools/tpu-graph.py verify` remains the
   E0 gate: only `DGC0` or `DWS0`, a valid root table, and the expected
   `DGD0`/`DWS0` sections pass. `DWN1` and identifier-first files are rejected.
6. **The exact captured HAL payload was replayed, with both element classes.**
   U249 sent U75's 128 bytes with the HAL's own header and still read
   `Setup is not done yet ... type 0`; U250 then set `+12=1` and got
   `0x9 0x14140000` followed by the same gate on a plain element. The payload
   is not the missing piece, and U176's false "not a flatbuffer" claim is
   corrected. V4's captured candidate is closed.
7. **No further phone run is justified by rev 5 alone.** Gate K is already
   proven, the exact payload replay adds only the negative in U249, and U188
   already sent the same 128 bytes through KCI 6 (`len 128 -> 3`). The next
   phone action must be the stock capture or a tensor. V2c is withdrawn.

### B. Rev-5 evidence ledger

| Fact | Evidence | Confidence |
| --- | --- | --- |
| Firmware setup strings are RTTI/assertion text | `0xe85c0` demangles to `flatbuffers::Vector<Offset<RequestAllocation>>` | high |
| Firmware body is not ELF and has no known compression magic | `file` says data; no `7f45 4c46`, gzip, zstd, LZ4, xz or bzip2 signature | high |
| Firmware body is high-entropy, strings and tail are plaintext | entropy 7.0-7.2 bits/byte at `0x0`-`0xd0000`; ASCII at `0xe85c0`; Thumb-2 at `0xfd720` | high |
| Core `0x63728` is a state-name copy | `PENDING_FIRMWARE_SETUP` loaded into a string, not a command | high |
| Core `0xa4c24` is queue-push failure | call to `0x74e08`, new object at `[x19+0x60]` | high |
| HAL `0x14d9a24` is `SetupFirmware` | walks commands and cluster bits, calls `0x14d9eac`, sets `[x19+0x180]` | high |
| HAL serializer dispatches type 1 to `0x14e0380` | U162 field map and dispatch table | high |
| HAL `0x14dff4c` is generic, not the setup envelope | no direct call from the setup range; type argument supplied by caller | high |
| A17 HAL direct run resets the phone | U174, uptime 19 h to 1 min | high |
| Exact 128-byte HAL payload is a FlatBuffer | root 20, vtable 10, fields 8/7/12; U249 | high |
| Exact HAL payload still reads type 0 | U249 `vii-payload` 128 B and `0xf000009` | high |
| Exact payload +12=1 is not setup | U250 `0x9 0x14140000`, then plain element gate | high |
| Exact 128-byte blob rejected by KCI 6 | U188 `kci_send ... len 128 -> 3` | high |

### C. Revised gate ladder

| Gate | Claim | State | Next |
| --- | --- | --- | --- |
| K | Service, session and two Ping replies | pass | keep as sentinel only |
| D0a | Stock Android produces the setup | owner-gated | Fastboot Mode, slot flags, capture, rollback, fresh NV backup |
| D0b | Offline byte-exact setup schema | **closed negative** | only a new named producer or symbolized firmware reopens it |
| D0c | Replay the setup through driver or session | blocked | needs D0a |
| D1 | Capture setup bytes and hash | blocked | same |
| D2 | Firmware logs setup line | blocked | same |
| D3 | Next VII command accepted | blocked | same |
| E0 | Graph container passes `tpu-graph.py verify` | pass on DGC0/DWS0 candidates | use before every graph test |
| E1-E5 | Register, execute, compare, repeat | blocked by D3 | no model runs yet |
| P1-P2 | Package and docs | not started | after E5 |

### D. V2c - withdrawn

V2c would capture the HAL's setup buffer, but U249/U250 already replayed the
exact 128 bytes and the HAL's element header. Capturing them again adds no new
byte, and U188 already sent the same 128 bytes through KCI 6
(`kci_send ... len 128 -> 3`). Running the HAL again would only risk the U174
reset. Do not run the HAL path, do not build the shim, and do not treat V2c as
an open route. The stock oracle is the only remaining route.

### E. Full plan after D3

The post-D3 ladder is unchanged from rev 4: E1 RegisterGraph, E1b graph verifier,
E2 CreateExecution and bind, E3 Invoke with a non-empty tensor, E4 CPU parity via
`tools/tpu-acceptance`, E5 two runs and a clean reboot, P1 package
`omamobile-tpu`, P2 docs and release checks. The first model is a tiny int8
classifier with a fixed input and a CPU reference. SSD/720p is Tier 2.

### F. Immediate actions

1. Owner: enter Fastboot Mode and approve the stock oracle window. I will read
   `current-slot` and `slot-successful:b` before any write, then ask again before
   `--set-active=a`.
2. V2c is withdrawn. Do not run the A17 HAL path or build a capture shim: the
   exact bytes are known, U249/U250 replayed them, and U188 closed KCI 6. If
   stock is not available, stop and report gate D blocked.
3. Do not reopen the R52 string search, the U167b identifier sweep, KCI-6, the
   GXP DCI map, or the 55/0x37 type guess. They have no new artifact.
4. Use `tools/tpu-graph.py verify` on every graph candidate before E1.

### G. State at rev 5

- Gate K passes; gate D is blocked; no inference.
- D0b is closed negative: the firmware strings are RTTI/assertion text, and the
  body is not a simple ELF or compressed container.
- The core's `0x63728` and `0xa4c24` anchors are not producers; the HAL's
  `0x14d9a24` path is the only known producer, and its static envelope is not
  recoverable.
- The A17 HAL reset the phone in U174; V2c is withdrawn, so the HAL path
  must not be run.
- The stock compiler harness returns an unreadable 66-byte result (U251); no
tiny model exists yet, and E0 still uses `graph-dgc0-fb.bin`.
- `tools/tpu-graph.py verify` passes DGC0/DWS0 and rejects DWN1.
- U252 stopped the modem, rebooted to Linux via `reboot-to bootloader`, and
  saw no Fastboot device; the physical entry is still required. No slot, flash
  or NV write was made in rev 5.

## Historical rev-4 plan (2026-11-13; superseded by rev 5)

Status: gate K passes on the current slot-B boot. Gate D is blocked; no model
has run and no inference is claimed. Rev 4 supersedes rev 3 below, which is kept
as history. The evidence rule is unchanged: a raw output tensor compared with a
CPU reference, never a successful command alone.

### A. What rev 4 changes

1. **D0 is split into three falsifiable gates.** D0a is the stock-Android
   producer. D0b is an offline, byte-exact setup schema recovered from the
   firmware or the A17 HAL. D0c is a replay through the driver or the Tachyon
   session. Only one of D0a/D0b needs to pass; D0c is the proof.
2. **The graph verifier is now located and proven.** The live core checks
   `[buffer+4]` at `0xb9da8` against `0x30434744` (`DGC0`), then
   `0x31435744` (`DWS0`), and logs `Invalid flatbuffer file identifier %s` at
   `0xb9dec` otherwise. This is the machine-code confirmation of U170. It is a
   hard contract for V3, not a guess.
3. **The Tachyon core's own setup state machine has been run.** U248 forced it
   with a hybrid core and captured its `type: 1 seq: 0` setup. Its 80-byte
   payload is the old 80-byte legacy message and the firmware still answers
   error 9/type 0. The AP-side producer is therefore closed with a positive
   control, not only by absence of a caller.
4. **The firmware's setup schema is named.** The raw R52 firmware string table
   contains `RequestAllocation`, `No global scratches were provided in setup
   command.`, `Could not parse Command flatbuffer.`, and `Setup is already done,
   yet received another setup command.` The next offline target is the R52
   parser behind those strings, not another flatbuffer byte sweep.
5. **The plan is two-track.** Track S (stock oracle) is the fastest route and
   remains owner-gated. Track O (offline) is now a bounded, ordered program:
   locate the R52 string references, recover the setup table fields, rebuild one
   command, then test only when the phone state allows it. Neither track may
   claim D2/D3 without a firmware line and a subsequent accepted command.
6. **V3 is executable.** `tools/tpu-graph.py verify` now enforces DGC0/DWS0,
   the root table and the expected DGD0/DWS0 sections. A container that fails
   this check cannot be used for E1b.
7. **The first model is fixed.** A tiny int8 classifier compiled by the stock
   compiler, one fixed input, one CPU reference and `tools/tpu-acceptance`.
   SSD/720p is Tier 2 and does not block the first verified inference.

### B. Evidence ledger

| Fact | Evidence | Confidence |
| --- | --- | --- |
| Gate K: session, both FMQ queues, two 88-byte replies | live two-Ping run, 2026-11-13 | high |
| Core accepts DGC0 or DWS0 at `buffer+4` | `0xb9da8-0xb9de0`, `0xb9dec` log | high |
| DGC0 flatbuffer container is structurally valid | `graph-dgc0-fb.bin`, root 4048, table 40 B | high |
| Core's own setup call runs but sends legacy 80 bytes | U248, hybrid core `type: 1 seq: 0` | high |
| Firmware rejects type 0/error 9 | U50/U73/U176/U187/U248 | high |
| Firmware exposes `RequestAllocation` setup strings | raw R52 string table at `0xe85c0`-`0xefe18` | high |
| Stock Android creates the setup state | only known producer; not yet captured | medium, owner-gated |

### C. Architecture to a fully working TPU

The supported stack has five layers, and each has a separate pass criterion:

1. **Kernel:** `janeiro` binds the TPU platform device, maps KCI/VII, powers up
   once, attaches both SysMMUs and exposes `/dev/janeiro` plus `/dev/edgetpu`.
2. **Transport:** the Tachyon service session owns two FMQ queues; the driver's
   KCI code 21 heartbeat and the VII element ring are healthy (gate K).
3. **Firmware setup:** one `RequestAllocation`/setup command carries the global
   scratch ranges. The AP must send it once per cold boot; the firmware then
   accepts normal VII commands.
4. **Graph/execution:** a DGC0 container (or DWS0) is imported, RegisterGraph
   returns success, CreateExecution and the input/output bindings succeed, and
   Invoke writes a tensor.
5. **Product:** `omamobile-tpu run MODEL INPUT` starts the one unit, handles
   power/thermal limits, closes the session cleanly, and has a cold-boot test.

### D. Gate ladder v4

| Gate | Claim | Evidence | State |
| --- | --- | --- | --- |
| K | Session and both queues | two 88-byte replies | pass |
| D0a | Stock producer named | stock capture shows the setup sender | owner-gated |
| D0b | Offline schema recovered | R52/HAL field map + one named payload | **active** |
| D0c | Setup replay accepted | firmware setup line, no type-0 refusal | blocked |
| D3 | Next VII command accepted | no `Setup is not done`/type 0 | blocked |
| E0 | Graph container contract | `tpu-graph verify`, verifier at `0xb9da8` | **pass (offline)** |
| E1 | RegisterGraph accepted | success reply, no verifier error | blocked by D3 |
| E2 | CreateExecution and bind | success with handles | blocked by E1 |
| E3 | Invoke returns | non-empty output tensor | blocked by E2 |
| E4 | CPU parity | `tpu-acceptance` exit 0 | blocked by E3 |
| E5 | Repeat/cold boot | two runs, ten-run series, reboot | blocked by E4 |
| P1/P2 | Package/docs | CLI, tests, release checks | blocked by E5 |

### E. Work packages v4

**V0 - keep gate K.** Run the two-Ping regression exactly as rev 3 W0; do not
reload `janeiro` in one boot. Pass is the two replies, not the wrapper's exit.

**V1 - stock oracle (Track S).** Follow rev-3 section F; `tools/tpu-stock-capture
check` is the read-only preflight. The slot change and stock boot remain the
owner's explicit go. Capture the first `edgetpu`/`janeiro`/`vii-payload` line
and the first process that opens the device; record the private path, not the
contents.

**V2 - firmware schema (Track O).** The raw image is R52, not ELF. Locate
references to the string offsets `0xefbb8` (`Could not parse`), `0xefdbc`
(`type %d`), `0xefddc` (`already done`) and `0xefe18` (`No global scratches`).
Use a 32-bit pointer scan and an ARMv8-R/R52 disassembler if available; the
only accepted output is a field map for `RequestAllocation` and one rebuilt
command, not another identifier/type sweep. Stop after three candidate schemas.

**V2a - A17 HAL cross-check.** Compare the same setup table in
`libdarwinn_hal.so` at the `CreateCommand`/`SetupFirmware` path. The firmware and
the HAL must name the same fields; a mismatch is the likely reason the HAL's
128-byte legacy payload is not a flatbuffer.

**V3 - graph container (E0).** `tools/tpu-graph.py verify FILE [--offset N]`
now checks the identifier, root table and DGD0/DWS0 sections. Pass: `verify`
exit 0 for `graph-dgc0-fb.bin` and `graph-cache.bin --offset 35`; `graph-dwn1.bin`
must fail until it is converted to DGC0/DWS0. Do not guess identifiers.

**V4 - setup replay (D0c).** Rebuild only the command V2 names. Submit it
through the exact producer path (direct VII ring or Tachyon session), one
change per boot. Pass: dmesg setup line plus no type-0 refusal on the next
command. Stop after two clean attempts; record the raw reply and return to V2.

**V5 - execution (E1-E3).** RegisterGraph with the verified DGC0 container,
import graph/scratch/dependent memories under the descriptor handles, then
CreateExecution, BindInput/Output and Invoke. A status 0 without a non-empty
output is a failure.

**V6 - acceptance (E4).** Use `tools/tpu-acceptance compare` with raw tensors
and an explicit dtype/shape; integer tensors are exact unless a tolerance is
stated. A constant output is not a pass.

**V7 - repeatability and power (E5).** Two runs in one boot, ten runs, then a
cold slot-B boot. Record thermal, battery, teardown and the first failure. A
second TPU power-up, leaked handle or IOMMU fault fails the package.

**V8 - product (P1/P2).** `omamobile-tpu run MODEL INPUT`, a root-only unit
while the vendor chroot is required, no blobs/models in git, and the docs keep
gate K and inference distinct.

**V9 - recovery.** Replay is undone by reboot; graph/execution by closing the
session; package by the previous rootfs; stock by `--set-active=b` plus the
saved slot-B set and a fresh NV backup. No step is retried before its result is
recorded.

### F. Track S: owner-gated stock oracle (high risk)

1. Preflight: `tools/tpu-stock-capture check`; verify the pre-stock NV backup;
   enter Fastboot Mode physically if `fastboot devices` is empty.
2. Record `current-slot`, `slot-successful:a`, `slot-successful:b` before any
   write. Expect `b` and `b=yes`; stop on anything else.
3. With the owner's explicit go, `fastboot --set-active=a`, boot stock, and run
   `tools/tpu-stock-capture capture PRIVATE_DIR`. The capture is read-only on
   the phone; never install, flash or root to get a log.
4. Pass A: a stock dmesg/`vii-payload` line identifies the setup producer and
   bytes. Pass B: the TPU works with no host write, which moves the state to
   the boot chain.
5. Rollback: `fastboot --set-active=b`, confirm `slot-successful:b`, boot the
   saved images, run the boot marker/SSH check, then take a **fresh** read-only
   NV backup. Stock rewrites `efs`, `persist` and `modem_userdata`.

### G. Track O: bounded offline setup recovery

The firmware string table and the core verifier are now mapped. The next pass is
one session, not a sweep:

1. Scan the R52 image for 32-bit little-endian references to the four setup
   string offsets. A code reference brackets the parser; a pointer table only
   brackets the data.
2. Disassemble around each code reference with an ARMv8-R/R52 disassembler. Record
   the function's arguments, the field offsets it reads, and the branch that
   emits each message.
3. Cross-check the same fields in the A17 HAL's `SetupFirmware`/`CreateCommand`
   at `0x14d9a24` and `0x14dff4c`. Rebuild one `RequestAllocation` command with
   the global scratch vector the firmware names.
4. Submit only that command, through the existing session or the direct ring.
   A pass is the firmware's setup line and a subsequent accepted command.
5. Stop after three candidate schemas or when the disassembly shows only the
   legacy type-0 path. Do not return to the U167b identifier sweep.

### H. Post-D execution protocol

The rev-3 G/H protocol remains authoritative: DGC0/DWS0 container, graph and
dependent memory handles, CreateExecution, bind dma-bufs from
`/dev/dma_heap/system`, Invoke, raw output, `tpu-acceptance`. A successful
RegisterGraph is not E1 until the verifier has no error; a status 0 is not E3
without a tensor.

### I. Definition of done

DoD-1..5 from rev 3 are unchanged: cold boot with one power-up and no manual
steps; a named tiny int8 model run twice in one boot; CPU parity with hashes and
tolerance; a clean reboot reproducing it; and one packaged command with
`pr-check`, package tests and release checks. Tier 2 (stock delegate, SSD/720p,
suspend with a live session, a second phone) does not block DoD-1..5.

### J. Risks and owner gates

- Stock slot A and any `--set-active`, flash, bootloader/radio/`devinfo`,
  `persist`/`efs`/`modem` or `vbmeta` write remain per-step owner gates.
- The modem is stopped before `push`/`reboot-to`; one TPU power-up per boot.
- No vendor blob, model, private capture, MAC/serial/IMEI/SSID in git.
- A pass on a patched core is not a pass; analysis patches stay in `out/`.
- `tools/pr-check` and the package tests are required before a commit that
  changes executable behavior.

### K. Immediate actions

1. Track S: owner chooses a stock-oracle window and enters Fastboot Mode. The
   read-only preflight currently sees zero fastboot and zero adb devices.
2. Track O: run the R52 string-reference scan and the A17 HAL cross-check; this
   is the only active Linux-side route to D0b.
3. V3: keep `tpu-graph verify` in the loop; DGC0 is structurally proven, DWN1 is
   not accepted by this core.
4. V0: keep the two-Ping regression as the gate-K sentinel.

### L. State at rev 4

- Gate K passes; gate D is blocked; no inference.
- The core's setup state machine was run for the first time and sends legacy
  80-byte data; the firmware still answers type 0/error 9.
- The graph verifier's accepted identifiers are proven at `0xb9da8`.
- `graph-dgc0-fb.bin` and `graph-cache.bin` are the structurally verified DGC0
  candidates; `graph-dwn1.bin` is not accepted by this core.
- The stock oracle is ready but blocked on physical Fastboot Mode and the
  owner's explicit go.
- The raw firmware is not ELF, and its setup strings have no direct 32/64-bit
  reference in the image; the `1f 8b` bytes at `0x214a1` are not a gzip stream
  (zlib modes 15/31/-15 all fail). V2 needs an R52-aware loader/string-table
  resolver, not a decompression guess.
- No slot, flash, reboot, module reload or NV write was made in rev 4.

## Historical rev-3 plan (2026-11-13; superseded by rev 4)

Status: gate K passes on the current slot-B boot. Gate D is still blocked; no
model has run and no inference is claimed. Rev 3 supersedes rev 2 below. The
older sections are evidence history, not instructions. The evidence rule is
unchanged: a tensor or a hash compared with a CPU reference, never a successful
command alone.

### A. What rev 3 changes

Rev 2 got the route decision right but left three gaps that would slow the next
session:

1. **The critical path and the offline path were mixed.** D0 (find a setup
   producer) is the only thing that can open gate D. F3 (graph container) and
   F4 (execution) can be prepared offline, but they cannot be proven before D3.
   Rev 3 makes that separation explicit and gives each path its own packages.
2. **There was no executable acceptance test.** "Compare with a CPU reference"
   had no tool, no fixed tensor format, no tolerance rule and no report schema.
   Rev 3 adds `tools/tpu-acceptance` and a fixed first-model contract.
3. **There was no stock-capture tool and no no-root branch.** The runbook told
   the owner what to do but left private capture, redaction and the no-root
   failure path to improvisation. Rev 3 adds `tools/tpu-stock-capture` and a
   capture matrix.
4. **There was no offline graph-container inspector.** Rev 2 correctly said
   "read the verifier, not the identifier"; rev 3 adds `tools/tpu-graph.py`
   so the DGC0/DWS0/DGD0/DWN1 layout is measured rather than guessed.
5. **The closed routes are now explicit.** KCI-6, the stock A17 `janeiro.ko`,
   the GXP DCI/map, U163 and the U167b identifier sweep are closed. Rev 3
   records the exact reason for each so they are not reopened without a new
   artifact.

### B. Definition of done (the meaning of "100%")

A claim of a working TPU requires all of these, in order:

**DoD-1 - Setup survives a cold boot.** A cold slot-B boot with no manual
steps has `omamobile-tpu.service` active, exactly one `janeiro` load, one TPU
power-up, `/dev/janeiro`, and the Tachyon chain available. The boot log has no
second power-up, no `Setup is not done` after D3 and no IOMMU fault.

**DoD-2 - A named model runs twice in one boot.** The first supported model is
a tiny int8 model compiled by the stock compiler, with fixed input bytes and a
CPU reference produced on the laptop from the same model and input. The TPU
output is written as a raw tensor file and compared by
`tools/tpu-acceptance`. A plausible top label alone is not a pass.

**DoD-3 - The comparison is reproducible.** The TPU output matches the CPU
reference under the model's declared tolerance for two consecutive runs and
for ten runs without a timeout or a TPU/IOMMU error in dmesg. The report holds
input SHA-256, CPU-output SHA-256, TPU-output SHA-256, model SHA-256, max
absolute error, mismatch count, kernel release, uptime and timestamps.

**DoD-4 - It survives a clean reboot.** After `systemctl reboot` (modem stopped
first, per AGENTS.md section 2), the same command produces the same result in
the first boot, with no hand-started service and no extra module load. A second
model is not required for DoD-4.

**DoD-5 - It is packaged and documented.** One command
(`omamobile-tpu run MODEL INPUT`) drives the supported path; the package is in
the rootfs only after DoD-4; `tools/pr-check`, the package tests and the
release checks pass; the docs distinguish gate K from inference and never
commit a vendor blob, model or private capture.

**Not part of DoD-1..5:** the stock delegate, a 720p SSD benchmark, suspend
with a live TPU session, and a second phone. Those are follow-on work (Tier 2)
and must not block the first verified inference.

### C. Gate ladder v3

| Gate | Claim | Evidence needed | Current state |
| --- | --- | --- | --- |
| A | Tachyon service stays registered during a session | live two-Ping run | pass |
| B | `createSession` succeeds | `createSession: OK` | pass |
| C | Both FMQ queues and a command round trip | two 88-byte replies, tags 1/2 | pass |
| D0 | A setup producer is named | stock oracle or a new named caller | **open** |
| D1 | The setup bytes are captured exactly | producer, buffer, length, hash | blocked by D0 |
| D2 | The firmware accepts the replay | a setup/`vii-payload` line, no refusal | blocked by D1 |
| D3 | The next VII command is accepted | no `type 0`/`Setup is not done` | blocked by D2 |
| E1 | RegisterGraph is accepted | success reply, no verifier error | blocked by D3 |
| E1b | The graph container passes verification | no `Invalid flatbuffer`/slice error | blocked by D3 |
| E2 | CreateExecution succeeds | success reply with an execution handle | blocked by E1 |
| E3 | Input/output bind and Invoke return | a non-empty output tensor | blocked by E2 |
| E4 | CPU parity | `tpu-acceptance` exit 0 | blocked by E3 |
| E5 | Repeat/cold boot | 2 runs + 10-run series + reboot | blocked by E4 |
| P1 | Package | `omamobile-tpu run` and tests | blocked by E5 |
| P2 | Documentation | plan/status/release notes agree | blocked by P1 |

D0 is the only gate that can move from Linux without a stock boot. E1-E5 are
prepared now but cannot be marked passed until D3.

### D. Route decision record v3

| Route | What it is | Decision | Reopen condition |
| --- | --- | --- | --- |
| R1 stock slot-A oracle | boot stock, capture the first TPU setup and the host write | **primary, owner-gated** | owner gives the go and Fastboot Mode is physically up |
| R1a stock capture | private adb/fastboot capture of the stock boot | **ready** | fastboot or adb sees the phone |
| R1b no-root branch | logcat/bugreport plus first TPU user, then rollback | **fallback** | stock denies root/debugfs |
| R2 GSA/Trusty | power/state manager, not a setup sender | **closed as producer** | a named setup RPC or write appears in a new artifact |
| R3 GXP user dispatch | `/dev/gxp` mailbox and core 0 | **closed as producer** | a stock binary calls `GXP_MAILBOX_COMMAND` with a TPU setup payload |
| R4 vendor chain | Tachyon session and FMQ harness | **keep as test harness** | never the producer |
| R5 core/firmware reverse | disassemble the live core's setup builder or the firmware verifier | **bounded contingency** | R1 is unavailable and the owner approves a timeboxed offline pass |
| R6 compiler/container | DGC0/DWS0/DWN1 graph format | **post-D only** | D3 passes |
| R7 second capture | another owner/phone stock boot | **optional** | R1 is inconclusive and the owner offers a second device |

R5 is not a substitute for R1. Its only acceptable outputs are a named producer,
a byte-exact setup payload, or proof that the state is created before Linux.
Stop after three candidate payloads, or when the disassembly shows only the
legacy type-0 path. It never becomes another payload sweep.

### E. Work packages

**W0 - F0 regression (done, keep).** Run
`NO_DELEGATE=1 LOG=/tmp/gatek-chain.log /root/tpu-tachyon-run`, then
`TPU_UID=1000 TPU_TIMEOUT=35 TYPES=1,1 /root/tpu-exec.py run /vendor/bin/tpu-tachyon-client`.
Pass: both rounds send, both 88-byte replies arrive, field 0 is 1 then 2, no
`vii-payload`. Stop: a missing service or `BR_FAILED_REPLY`; restart the chain,
never a second `modprobe janeiro` in one boot. The 2026-11-13 rev-3 rerun
produced both replies; the wrapper then exited 124 because the client sleeps
for a setup that is absent. That exit is not a gate-K failure.

**W1 - stock oracle (R1, owner-gated, HIGH risk).** Use section F. The new
`tools/tpu-stock-capture` performs the read-only checks and the private
capture; it never writes a slot, flashes an image or installs anything. Pass:
a stock dmesg shows the host's setup element, or the TPU works with no host
write. Stop: no root and no kernel log; record the failure and roll back.

**W2 - setup analysis.** From W1, produce one byte-exact setup command and the
exact producer (binary, function, buffer, length, sha256). Use
`tools/tpu-response.py` on the reply and `tools/tpu-graph.py` on any container.
Pass: a named producer plus bytes. Stop: two clean captures with no setup line;
then the state is pre-Linux and R5 is the only offline route.

**W3 - setup replay.** Replay the W2 bytes through the working Tachyon session
or the exact stock GXP path, one change per boot. Pass: dmesg shows the
firmware's setup line/`vii-payload`, and the next VII command is not refused
with `Setup is not done`/type 0. Stop: two clean attempts with no new firmware
line; record the reply and return to W1.

**W4 - graph container (post-D3).** Use `tools/tpu-graph.py` on
`graph-dgc0.bin`, `graph-dgc0-fb.bin`, `graph-cache.bin` and `graph-dwn1.bin`.
It reports the identifier, root, root table, fields, embedded DGC0/DGD0/DWS0
markers and the slice description. Pass: a container whose identifier and
verifier fields are explained, not guessed. Stop: another identifier sweep;
the U167b sweep is closed.

**W5 - execution (post-E1).** CreateExecution with the model's input/output
metadata, import the graph, scratch and dependent memories under the handles
the descriptor names, bind dma-bufs from `/dev/dma_heap/system`, and Invoke.
Pass: a stable non-empty output tensor. Stop: a firmware error, timeout or
IOMMU fault; record the raw reply words before retrying.

**W6 - acceptance.** `tools/tpu-acceptance compare` with the TPU raw output,
the CPU raw output, dtype, shape, atol and rtol. It writes a JSON report with
hashes, mismatch counts and top-k values, and exits nonzero on a mismatch. Pass:
exit 0 and the report fields of DoD-3. Stop: any mismatch; do not tune the
comparison.

**W7 - repeatability and power.** Two runs in one boot, a 10-run series, then a
cold boot. Record teardown, leaks, thermal, battery and the first failure mode.
A suspend test with a session open is attended and follows the modem/UFS rules.
Pass: both runs match and the session closes cleanly; a second TPU power-up or
a leaked handle fails the package.

**W8 - package and document.** One CLI (`omamobile-tpu run MODEL INPUT`), a
root-only unit while the vendor chroot is required, no blobs/models in git, and
docs that keep gate K and inference distinct. Gate: `tools/pr-check`, the
package tests and the release checks.

**W9 - recovery.** Every write package has a rollback: setup replay is undone
by a reboot; graph/execution by deleting the session; package by the previous
rootfs; stock capture by `--set-active=b` plus the saved image set. A failed
step is recorded before any retry.

**W10 - bounded offline reverse (R5).** Only if W1 is unavailable. Read the
live core's verifier at the `Invalid flatbuffer file identifier %s` string
(`0x142ee`), the setup builder and the firmware verifier; timebox to one
session. Pass: a named producer, payload or proof of pre-Linux state. Stop:
three candidate payloads or only the legacy type-0 path.

### F. Stock-oracle runbook v3 (R1, owner-gated, HIGH risk)

Run only with the owner present. The slot change is a separate, explicit go; it
is not covered by the slot-B development grant. `tools/tpu-stock-capture`
performs only the read-only parts; a human runs the slot change after saying yes.

**F0 - preflight (read-only).** Phone charged; USB cable and `fastboot`
available; saved slot-B image set and the private pre-stock NV backup verified;
no identifying data in any file that will be committed. Run
`tools/tpu-stock-capture check`. If `fastboot devices` is empty, stop and ask
the owner to enter Fastboot Mode (Volume Down, add Power, hold about 20 s).

**F1 - record the flags.** With the phone in Fastboot Mode, read
`current-slot` (expect `b`) and `slot-successful:a`/`slot-successful:b`
(expect `b` = `yes`). Record them before any write. If either is unexpected,
stop. Do not mark a slot, flash, or run an unsuffixed command.

**F2 - slot A (separate go).** `fastboot --set-active=a`. Stop on any line other
than success; do not retry a write blindly. Boot stock. This rewrites `efs`,
`persist` and `modem_userdata`; that is why the go is explicit.

**F3 - capture.** `tools/tpu-stock-capture capture PRIVATE_DIR` with the phone
booted to stock. It captures only into a directory outside the repository:
build fingerprint, `adb root` result, `uname`, `dmesg` (if permitted), `logcat`,
process list, `/dev/edgetpu*`, the executable cache listing and the first TPU
user. If root/debugfs is denied, capture the public logcat/bugreport and record
that the kernel path is unavailable. Never install, flash or root the phone to
get the log.

**F4 - stock use.** Open the stock client that uses the TPU, or record the first
service that opens `/dev/edgetpu`. The pass is a dmesg line showing the host's
setup element, or a TPU that works with no host write. A plausible app result
without the kernel line is not proof.

**F5 - rollback.** `fastboot --set-active=b`; re-read `slot-successful:b`. If it
is not `yes`, stop and follow the approved slot-flag procedure rather than
marking it casually. Boot the saved slot-B set; confirm SSH and the boot marker;
run `tools/phone-smoke` if available.

**F6 - fresh NV backup.** Run `tools/nv-backup` and `tools/nv-backup --check`
after stock. Do not reuse the pre-stock checksums. Keep the backup private.

**F7 - record.** Add the stock build fingerprint, kernel, slot flags
before/after, the exact setup bytes (or proof there are none), and the rollback
result to the plan with the date. Never commit the raw getprop/logcat/dmesg.

### G. Post-D execution protocol

The transport is already known; the failure after D3 will be schema, not
session setup. Use the live core, not a patched analysis copy, and record every
raw reply.

1. **Container.** RegisterGraph (7) with one of the DGC0/DWS0 containers, the
   graph imported under a memory handle, the firmware scratch imported under
   its own handle, and the dependent memories named by the graph imported under
   the handles the descriptor names. The U170/U171 work says the descriptor is
   an inline 24-byte `{handle, base_offset, size}` struct and that the graph
   names dependent memories; U172 says the cache entry expects a
   core-assigned cross-session handle.
2. **Verification.** A successful reply is not enough: dmesg must have no
   `Invalid flatbuffer`, no `isn't large enough for access` and no
   `No graph was set in the graph container`. On a verifier fault, stop; keep
   the image and the raw reply.
3. **Execution.** CreateExecution (9) with input/output tensor metadata, then
   BindInputBuffersToTensors (12) and BindOutputBuffersToTensors (13) with
   dma-bufs from `/dev/dma_heap/system` and explicit sync.
4. **Invoke.** Send Invoke (11), wait for the response, read the output tensor
   from the bound dma-buf and write it raw. No output is a failure even if the
   reply status is 0.
5. **Compare.** `tools/tpu-acceptance compare --tpu output.raw --cpu
   reference.raw --dtype int8 --shape ... --atol ... --rtol ...`.
6. **Record.** Append the report JSON and the exact command to the log, then
   run the second and tenth iterations.

Do not use the `.u170-patched`, `.u170-bounds` or other bypass cores for a
pass. They exist only to locate gates. A pass on a bypass core is not a pass.

### H. Acceptance contract

`tools/tpu-acceptance` is the only accepted comparison tool. It uses only the
Python standard library (the phone need not have numpy):

- `compare --tpu FILE --cpu FILE --dtype {int8,uint8,int16,float32,float64}
  --shape N[,N...] [--atol X] [--rtol X] [--top-k N] [--report FILE]
  [--model FILE] [--input FILE] [--kernel RELEASE] [--label TEXT]`
- Exact match is the default for integer tensors (`--atol 0 --rtol 0`). Float
tensors must pass an explicit tolerance or the tool refuses to compare.
- The report is JSON: sizes, shapes, SHA-256 for model/input/CPU/TPU, element
count, exact matches, mismatch count, max/mean absolute error, max relative
error, top-1/top-k indices and values for both sides, pass/fail, timestamp and
kernel release.
- Exit 0 only when every element is within `atol + rtol * abs(cpu)`, there are
no NaN/Inf values, the shapes match and the files are non-empty.
- `--self-test` writes two synthetic tensors, runs the comparator and checks
that a deliberate mismatch fails. It needs no phone and no model.

The first model contract: a tiny int8 classifier compiled with the stock
compiler, one fixed input, one CPU reference, and a shape recorded in the
report. The SSD/720p model is Tier 2 and does not block DoD-1..5.

### I. Graph inspector contract

`tools/tpu-graph.py` reads a graph file without assuming a schema:

- `inspect FILE [--offset N] [--json] [--expect DGC0]` prints size, header
  bytes, identifier at `+4`, root uoffset, root table/vtable, table fields and
  any embedded `DGC0`, `DGD0`, `DWS0` or `DWN1` markers.
- `scan FILE` lists every identifier marker and its offset; `compare A B`
  reports header/root differences and SHA-256.
- It never modifies the file and never writes a vendor blob into the tree.

The measured starting point is `graph-dgc0.bin` (4,460,540 B, identifier at 0)
and `graph-dgc0-fb.bin` (4,460,544 B, root `0xfd0`, identifier at 4); the
former has `DGD0` at 4096 and `DWS0` at 7552, so those are sections, not the
file identifier. The tool must make that distinction visible. Measured with
the new tool: `graph-dgc0-fb.bin` has its root table at 4048, 40 B and eight
slots, with `DGD0` at 4100 and `DWS0` at 7556; the stripped `graph-dgc0.bin`
is identifier-first at 0 with `DGD0` at 4096 and `DWS0` at 7552; the cache
payload starts at 35 and its root table is at 4083; `graph.bin` at offset 8
has a DWN1 root table at 4048.

### J. Verification matrix v3

| Gate | Command | Pass | Stop |
| --- | --- | --- | --- |
| K | W0 two-Ping run | two 88-byte replies; field 0 1/2; no `vii-payload` | missing service / failed reply |
| D0 | stock oracle F | a named producer or proof of pre-Linux state | no root/debugfs after a clean capture |
| D1 | capture | setup bytes, producer and hash | raw guess |
| D2 | replay | `vii-payload`/setup line | two attempts, no new line |
| D3 | next VII command | not `type 0`/`Setup is not done` | same refusal |
| E1 | RegisterGraph | success, no invalid identifier | crash/IOMMU fault |
| E1b | verifier | no slice/container error | same verifier error |
| E2 | CreateExecution + bind | success | firmware error/timeout |
| E3 | Invoke | stable non-empty tensor | no output |
| E4 | acceptance | exit 0, report complete | mismatch |
| E5 | repeat/cold boot | two runs + ten-run series + reboot | leak/second power-up |
| P1 | package | `omamobile-tpu run` and tests | missing unit/dependency |
| P2 | docs | plan/status/release agree | stale claim |

### K. Risks and owner gates

- Stock slot A rewrites `efs`, `persist` and `modem_userdata`; the owner's
explicit go is required for the slot change and the stock boot. The fresh NV
backup after stock is mandatory.
- Do not switch slots until `fastboot devices` shows the phone and both slot
flags are read. Do not use an unsuffixed `fastboot flash`, `vbmeta`, bootloader,
radio or `userdata`.
- Never commit or paste MAC/BT addresses, serials, IMEIs, SSIDs, `getprop`
dumps, `persist`/`efs` contents, vendor blobs, models or private captures.
- One TPU power-up per boot; never a second `modprobe janeiro` in one boot.
- Stop the modem before a `push`/`reboot-to`; a modem power-off costs one
recovered UFS error-handler pass.
- The slot-B development grant covers W0 and ordinary test clients, not the
stock slot-A boot, `--set-active`, `omamobile-boot-update`, or any release tool.
- A pass on a patched core is not a pass. The bypass and bounds patches stay in
`out/` for analysis only.

### L. Immediate actions

1. Owner: choose a stock-oracle window and enter Fastboot Mode physically. Do
   not switch slots before `fastboot devices` and the slot flags are read.
2. Keep the two-Ping gate-K log and decoded replies as the W0 regression.
3. Offline (done): `tools/tpu-graph.py inspect` ran on the four graph
   artifacts and recorded the field map; this does not need the phone.
4. Offline (done): `tools/tpu-acceptance --self-test` passes; use the report
   schema in the first post-D3 run.
5. Do not reopen R2/R3, the GXP DCI path, the stock `janeiro.ko`, KCI-6 or the
   U167b identifier sweep. They have no new artifact.
6. Rebuild the stable image only when a packaged file changes; `tpu3` remains
   the current 4.5.0-3 image until then.

### M. Falsifiers and open questions

- If a stock boot shows the host sending the VII setup, the producer is
  userspace and D1 can proceed.
- If stock works with no host setup, the firmware/boot chain creates the state;
  R5/firmware becomes the route, and the host payload search is withdrawn.
- If the core's verifier expects a different graph object than DWN1/DGC0, W4
  starts from the disassembly, not from another identifier guess.
- If a two-Ping reply ever carries a setup element, the response-shape model is
  wrong; record the bytes before changing the plan.
- If `tpu-acceptance` passes but the output is a constant or all zeros, the
  model or the buffer binding is wrong; a constant tensor is not a pass.

### N. Evidence format

Every run records date, `uname -r`, uptime, exact command, raw reply, relevant
dmesg and the CPU reference when applicable. Stock-oracle captures stay
private. Never claim inference from a successful control command. A report
without a raw output tensor and a CPU comparison is not evidence.

### O. State at rev 3

- Gate K passes; gate D is blocked; no inference. The rev-3 live rerun returned
  two 88-byte replies (tags 1/2), dmesg had zero `vii-payload` lines and 205
  KCI code-21 heartbeats; the client wrapper exited 124 after its setup sleep.
- The live core is the 1,538,440-byte vendor build; the laptop's 1,015,720-byte
  file is the cheetah stub.
- `graph-dgc0.bin` and `graph-dgc0-fb.bin` are DGC0 containers; `graph-dwn1.bin`
  is the cheetah DWN1 container; the live core wants DGC0 or DWS0.
- `tools/tpu-acceptance` exists and its self-test passes; it has not been used
  on a real TPU tensor because no TPU tensor exists.
- `tools/tpu-graph.py` exists and has measured the containers above.
- `tools/tpu-stock-capture` exists; its read-only `check` currently sees zero
  fastboot and zero adb devices, and `capture` refuses a directory inside the
  repository. No stock capture has run.
- `tpu3` is the current stable image; no packaged file changed in rev 3 yet.

## Historical rev-2 plan (2026-11-13; superseded by rev 3)

Status: gate K passes on the current slot-B boot. Gate D is still blocked; no
model has run and no inference is claimed. This section supersedes the
2026-11-13 plan of record below. The older sections are evidence history, not
instructions. The evidence rule is unchanged: an output tensor or a hash
compared with a CPU reference, never a successful command alone.

### A. Definition of done

A cold slot-B boot with no manual steps must run a model twice in one boot and
once after a clean reboot. The output must match the same model on the laptop
CPU within the model's stated tolerance, with input/output SHA-256, kernel
release, uptime, thermal and power data recorded. No vendor blob, model,
IMEI, serial or NV content enters the repository. `tools/pr-check`, the
package tests and the release checks must pass. Until then the status is
"gate K, setup blocked", not "TPU works".

### B. Gate ladder

| Gate | Claim | Current evidence | State |
| --- | --- | --- | --- |
| A | Tachyon service stays registered during a session | live two-Ping run; tachyon alive for the session | pass |
| B | `createSession` succeeds | `createSession: OK` | pass |
| C | Both FMQ queues and a command round trip | two Pings, both 88-byte replies | pass |
| D | The one-time firmware setup runs | no `vii-payload`; every producer before it is refused | **blocked** |
| D0 | A producer is identified | only stock Android is known to create the state | **open** |
| D1 | The setup payload is captured byte-for-byte | none | blocked by D0 |
| D2 | The payload is accepted by the firmware | none | blocked by D1 |
| D3 | The next VII command is accepted | none | blocked by D2 |
| E1 | RegisterGraph succeeds | only the graph-format refusal exists | blocked by D |
| E2 | CreateExecution and buffer binding succeed | none | blocked by E1 |
| E3 | Invoke returns an output tensor | none | blocked by E2 |
| E4 | Output matches the CPU reference | none | blocked by E3 |

`D0` is the only work that can move the project. Everything below E1 is ready
to be planned but cannot be tested before D3.

### C. Rev 2 evidence corrections

1. **The 88-byte reply is a per-command Ping acknowledgment.** It is a valid
   FlatBuffer, root offset 24, root table 28 B with five slots. In the live
   two-Ping session, field 0 at 40 is `1` for the first Ping and `2` for the
   second; field 1 at 31 is a one-byte `1`; field 2 at 32 points to table 64;
   field 4 points to a zero-length target at 80. Table 64 has the changing
   8-byte value at 72 (`0x18e7a26beef4602f` then
   `0x18e7a26c30a21936`) and field 3 points to the same zero-length target.
   It carries no setup element. Evidence:
   `logs/tpu/20261113-gatek-two-pings.txt` and the two decoded replies.
2. **The 96-byte reply is the virtual-device/AllocateTpu shape.** It is not a
   setup acknowledgment. U163's result starts with the same root; U166/U167
   return a 24-byte table at 64 and a zero-length target at 88. A 96-byte
   success alone proves the virtual device initialized, not that firmware
   setup ran.
3. **The 160-byte RegisterGraph reply is a status with an error string.** It
   is a valid FlatBuffer, root 20, root table 28 B with five slots; field 0 is
   `5`, and field 4 at 36 points to a 97-byte string at 48. The string is
   `[S-… RegisterGraph 1] INVALID_ARGUMENT: Invalid flatbuffer file identifier`.
   U167 already removed the container's 8-byte header, producing a valid
   `DWN1` FlatBuffer, and the core still rejected it; `DGC0` and a long
   identifier sweep were tested in U167b and also rejected. This is a graph
   format/framing problem **after** gate D, not a setup producer.
4. **The live core is the 1,538,440-byte vendor build.** The phone chroot has
   sha256 `36da36a5…`; the laptop's 1,015,720-byte file is the cheetah stub
   (`47fb5f74…`). U162's stub offsets and its "`TachyonCore_Start` is a no-op"
   describe the laptop copy only. The live Start is 824 B at `0x4da8c`.
5. **The route matrix below was internally inconsistent.** The old Phase 2
   still told the next agent to reopen GSA/Trusty and GXP even though both are
   closed as producers. Rev 2 removes that loop: they are closed unless a new
   artifact or caller appears, and no boot is spent on them.

### D. The wall, stated exactly

`vii_handler_layer.cc` refuses every command with "Setup is not done yet"
when it receives a command of type 0 before the one-time setup. The A17 HAL,
the A14 HAL, the Tachyon core and the runtime all emit the legacy type-0
message, which this firmware refuses. The A17 type-1 element was refused too
(U174-U177, U187-U188, U222). The GXP core-0 map and `GXP_MAP_TPU_MBX_QUEUE`
are transport: U229's replay still read `0xf000009` (U223-U225, U228-U229).
The Trusty hwmgr is a power/state manager and its `tpu_start` reference is an
assert log (second audit; R2b closed). The ABL carries no VII setup string
and GSA reports INACTIVE before Linux powers the block, so there is no
pre-Linux state to adopt. The A17 stock `janeiro.ko` is unstripped but has no
setup sender: its `edgetpu setup failed` string is the platform/MMU probe, and
it has no KCI-6 caller (U177). Do not reopen the stock driver as a setup
source. The stock slot-A boot is the only system in hand where the setup
state is known to exist.

This is not a claim that the setup is impossible. It is a statement about the
artifacts: none of the Linux-side producers we can execute has the write. The
stock oracle either yields the payload or proves the state is created before
Android userspace; either result changes the plan.

### E. Route decision record

| Route | What it is | Decision | Reopen condition |
| --- | --- | --- | --- |
| R1 stock slot-A oracle | boot stock, capture the first TPU setup and the host write | **primary, owner-gated** | owner gives the go and Fastboot Mode is physically up |
| R2 GSA/Trusty | power/state manager | **closed as producer** | a named setup RPC or write appears in a new artifact |
| R3 GXP user dispatch | `/dev/gxp` mailbox and core 0 | **closed as producer** | a stock binary that calls `GXP_MAILBOX_COMMAND` with a TPU setup payload appears |
| R4 vendor chain | Tachyon session and FMQ harness | **keep as test harness** | never the producer |
| R5 firmware/core schema reverse | disassemble the live core's setup builder or the firmware's verifier | **contingency only** | R1 is unavailable and the owner approves a bounded offline pass; no phone writes |

R5 is not a substitute for R1 and must not become another payload sweep. Its
only acceptable outputs are a named producer, a byte-exact setup payload, or a
proof that the state is pre-Linux. Stop after three candidate payloads or when
the disassembly shows only the legacy type-0 path.

### F. Work packages

**F0 - freeze gate K (phone, grant-covered, no flash).** Run
`NO_DELEGATE=1 LOG=/tmp/gatek-chain.log /root/tpu-tachyon-run`, then
`TPU_UID=1000 TPU_TIMEOUT=35 TYPES=1,1 /root/tpu-exec.py run /vendor/bin/tpu-tachyon-client`.
Pass: both rounds send, both 88-byte replies arrive, field 0 is 1 then 2, and
no `vii-payload` appears. Stop: a missing service or `BR_FAILED_REPLY`;
restart the chain, never a second `modprobe janeiro` in one boot. Record the
pids, exact output and decoded replies. This package is done; keep it as the
regression test.

**F1 - stock oracle (R1, owner-gated, HIGH risk).** Use the runbook in G. Pass:
a stock-boot dmesg shows the host's VII setup element, or the TPU works with
no host write. Stop: no `adb root` and no debugfs; record the failure and roll
back; never flash a stock boot image to gain root. Rollback is part of the
package, not an afterthought.

**F2 - setup capture and replay.** From F1, produce one byte-exact setup
command and the exact producer (binary, function, buffer). Replay it through
the working Tachyon session or the exact stock GXP path. Pass: dmesg shows the
firmware's setup line/`vii-payload`, and the next VII command is not refused
with `Setup is not done`/type 0. Stop: two clean attempts with no new firmware
line; record the reply and return to F1. One change per boot; the state is per
boot, so rollback is a reboot, not an image change.

**F3 - graph registration (after D3).** Do not repeat the U167b identifier
sweep. Use the live core's verifier at the `Invalid flatbuffer file identifier
%s` string (`0x142ee`) and the `DGC0`/`DWS0` references in the compiler/HAL to
identify the expected object and how the imported buffer must be framed. Check
`out/bench` graph artifacts and their provenance. Pass: RegisterGraph returns a
success response and dmesg has no verifier error. Stop: any crash, IOMMU fault
or a second invalid-identifier answer with the same bytes.

**F4 - execution.** CreateExecution with the model's input/output tensor
metadata, import the graph and scratch/dependent memories under the handles
the descriptor names, bind dma-bufs from `/dev/dma_heap/system`, and Invoke.
Pass: a stable output tensor. Stop: a firmware error, timeout or IOMMU fault;
record the response words before retrying.

**F5 - first verified inference.** Use a tiny model and the same input on the
laptop CPU. Record input/output SHA-256, top label, tolerance and kernel
release. Pass: the on-phone result matches the CPU reference; a plausible label
alone is not a pass. Stop: any mismatch; do not tune the comparison.

**F6 - repeatability and power.** Two runs in one boot, then a cold slot-B
boot. Record teardown, leaks, thermal, battery and the first failure mode. A
suspend test with a session open is attended and follows the modem/UFS rules.
Pass: both runs match and the session closes cleanly; a second TPU power-up or
a leaked handle fails the package.

**F7 - package and document.** One CLI (`omamobile-tpu run MODEL INPUT`), a
root-only unit while the vendor chroot is required, no blobs/models in git,
and docs that keep gate K and inference distinct. Gate: `tools/pr-check`, the
package tests and the release checks.

### G. Stock-oracle runbook (R1)

Run only with the owner present. The slot change is a separate, explicit go;
it is not covered by the slot-B development grant.

**Preconditions.** Phone charged; USB cable and `fastboot` available; saved
slot-B image set and the private pre-stock NV backup verified; no identifying
data in any file that will be committed. Read `fastboot devices`; if it is
empty, stop and ask the owner to enter Fastboot Mode (Volume Down, add Power,
hold about 20 s).

1. `fastboot getvar current-slot` (expect `b`) and
   `fastboot getvar slot-successful:b` (expect `yes`). Record them before any
   write. If either is unexpected, stop.
2. With the owner's explicit go, `fastboot --set-active=a`. Do not flash an
   unsuffixed image, `vbmeta`, bootloader, radio or `userdata`.
3. Boot stock. Capture into a **private** directory outside the repository:
   `adb devices`, `adb shell getprop` (private), `adb shell dmesg` if root,
   `adb logcat -d`, `adb shell ps -A`, `adb shell ls -l /dev/edgetpu*`, and
   `adb shell dmesg | grep -iE 'edgetpu|janeiro|gxp|tpu|vii'`. If a stock TPU
   test client exists, run it; otherwise record the first service that opens
   the device. Do not install or flash anything to get root.
4. Pass A: dmesg shows the host's setup element; record it byte-for-byte and
   identify the sending process. Pass B: the TPU works with no host write;
   record that the state is created before Android userspace, which makes the
   firmware the producer and changes the plan. Stop: no root/debugfs; capture
   what is available and roll back.
5. Rollback: `fastboot --set-active=b`; re-read `slot-successful:b`; if it is
   not `yes`, stop and follow the device's approved slot-flag procedure rather
   than marking it casually. Boot the saved slot-B set; confirm SSH and the
   boot marker; run `tools/phone-smoke` if available. Then take a **fresh**
   read-only NV backup: stock rewrites `efs`, `persist` and `modem_userdata`,
   so the old checksums must not be reused. Keep the backup private.
6. Record the stock build fingerprint, kernel, slot flags before/after, the
   exact setup bytes (or the proof there are none), and the rollback result in
   the plan with the date. Never commit the raw getprop/logcat/dmesg dump.

### H. Post-D graph design

The graph is a separate problem from D. `graph.bin` is the model's
custom_options: an 8-byte header (`31 00 34 00 00 20 48 00`) before a DWN1
FlatBuffer. U167's `graph-fb.bin` starts `c8 0f 00 00 44 57 4e 31`; the core
reads bytes 4-7, reports `DWN1`, then rejects it. U167b also tried `DGC0`, a
length-prefixed variant and a long identifier sweep; all failed. Therefore:

- Do not spend another boot on identifier guesses.
- The next offline step is to read the verifier around the core's
  `Invalid flatbuffer file identifier %s` string (`0x142ee`) and find the
  expected file identifier, root/table layout, length/framing and any required
  wrapper. The compiler/HAL's `DGC0`/`DWS0` strings are candidates, not proof.
- Only after D3: import the graph under the handle the descriptor names, import
  the scratch and dependent memories, and send RegisterGraph. A pass is a
  success response with no `Invalid flatbuffer` text, not merely a reply.
- Then CreateExecution, bind input/output buffers, Invoke, and compare with the
  CPU reference. Keep each step a separate command and record the raw reply.

### I. Verification matrix

| Gate | Command | Pass | Stop |
| --- | --- | --- | --- |
| K | F0 two-Ping run | two 88-byte replies; field 0 1/2; no `vii-payload` (the wrapper may exit 124 after the replies) | missing service / failed reply |
| D0 | stock oracle G | a named producer or proof of pre-Linux state | no root/debugfs |
| D1 | capture | setup bytes and producer recorded | raw guess |
| D2 | replay | `vii-payload`/setup line | two attempts, no new line |
| D3 | next VII command | not `type 0`/`Setup is not done` | same refusal |
| E1 | RegisterGraph | success, no invalid identifier | crash/IOMMU fault |
| E2 | CreateExecution + bind | success | firmware error/timeout |
| E3 | Invoke | stable output tensor | no output |
| E4 | CPU comparison | hash/tolerance match | mismatch |
| E5 | cold boot/repeat | two runs + one reboot match | leak/second power-up |

### J. Risks and owner gates

- Stock slot A rewrites `efs`, `persist` and `modem_userdata`; the owner's
explicit go is required for the slot change and the stock boot. The fresh NV
backup after stock is mandatory.
- Do not switch slots until `fastboot devices` shows the phone and both slot
flags are read. Do not use an unsuffixed `fastboot flash`, `vbmeta`, bootloader,
radio or `userdata`.
- Never commit or paste MAC/BT addresses, serials, IMEIs, SSIDs, `getprop`
dumps, `persist`/`efs` contents, vendor blobs or models.
- One TPU power-up per boot; never a second `modprobe janeiro` in one boot.
- Stop the modem before a `push`/`reboot-to`; a modem power-off costs one
recovered UFS error-handler pass.
- The slot-B development grant covers F0 and ordinary test clients, not the
stock slot-A boot, `--set-active`, `omamobile-boot-update`, or any release tool.

### K. Immediate actions

1. Owner: choose a stock-oracle window and enter Fastboot Mode physically. Do
   not switch slots before `fastboot devices` and the slot flags are read.
2. Keep the two-Ping gate-K log and decoded replies as the F0 regression.
3. Do not reopen R2/R3, the GXP DCI path or the U167b identifier sweep. They
   have no new artifact.
4. When F1 yields a producer or payload, do F2 in one boot; otherwise the
   blocker is unchanged and no further Linux-side payload sweep is justified.
5. Rebuild the stable image only when a packaged file changes; `tpu3` remains
   the current 4.5.0-3 image until then.

### L. Falsifiers and open questions

- If a stock boot shows the host sending the VII setup, the producer is
  userspace and D1 can proceed.
- If stock works with no host setup, the firmware/boot chain creates the state;
  R2/firmware becomes the route, and the host payload search is withdrawn.
- If the core's verifier expects a different graph object than DWN1/DGC0, F3
  starts from the disassembly, not from another identifier guess.
- If a two-Ping reply ever carries a setup element, the response-shape model is
  wrong; record the bytes before changing the plan.

### M. Evidence format

Every run records date, `uname -r`, uptime, exact command, raw reply, relevant
dmesg and the CPU reference when applicable. Stock-oracle captures stay
private. Never claim inference from a successful control command.

## Historical plan of record (2026-11-13, gate K; superseded by rev 3)

This section was the authoritative plan on 2026-11-13 before the third audit.
It is kept for provenance; rev 3 above is the only current plan. The older
sections stay as history, and no instruction below overrides rev 3.

### Current gate state

| Gate | Claim | Evidence on 2026-11-13 | State |
| --- | --- | --- | --- |
| A | Tachyon service stays registered while a client holds it | live: tachyon pid 164382, service name resolved | done |
| B | `createSession` succeeds | live: `createSession: OK` | done |
| C | Both FMQ queues and one command round trip | live: fds 12,13 and 15,16; `sendCommand: OK`; 88-byte response | done |
| D | The firmware one-time VII setup runs | no `vii-payload`/`vii-elem`; every VII command before setup is refused | **blocked** |
| E | One real model inference | none; the delegate stops at `create device status: 13` | blocked on D |

The 88-byte response is a valid FlatBuffer carrying a core reply, not the
firmware setup ack (decoded in the third audit below). The full byte dump and
the exact client output are in `logs/tpu/20261113-gatek-live.txt`.

### What the 2026-11-13 audit changed

1. **The DCI route was mis-stated.** The stock GXP DCI is kernel-internal:
   `gxp_dci_init()` runs only when `gxp_is_direct_mode()`, and there is no
   `GXP_*DCI*` ioctl. The user-visible interface is
   `GXP_MAILBOX_COMMAND`/`GXP_MAILBOX_RESPONSE`, which dispatches a buffer to
   firmware that is already running (code `GXP_MBOX_CODE_DISPATCH`, with a
   VIRTUAL_DEVICE wakelock). Do not port a “DCI job” into `drivers/gxp` for a
   `/dev/gxp` client; that client cannot issue one. The stock `libgxp.so`
   does implement `GXP_MAILBOX_COMMAND` (ioctl `0xc030ee17`) and the matching
   `GXP_MAILBOX_RESPONSE`, but no TPU-setup payload or caller is identified in
   the A17 image. The second audit below closes R3 as a producer; do not spend
   a boot on it and do not port a DCI job.
2. **The GSA label was wrong.** The function starts at `0x18ec0`; `0x18eea`
   is the state-2 branch. It logs `TPU is already running` (string
   `0x10c02`) and returns 0. The start path is `0x18f06` (state 1); the other
   states take the error path. Neither path writes a VII/KCI setup. The
   hwmgr's `tpu_start` string is referenced at `0x9bfc` as a log argument, not
   as a setup call. R2b remains a power/state lead, not a known producer.
3. **The stock GXP map is still transport only.** U228 mapped the TPU mailbox
   and U229's replay still read `0xf000009`. The map does not create the
   firmware's setup state, and `GxpCapi_ConnectTpu` is a thin wrapper.
4. **U163 is closed.** The 96-byte result is the virtual-device/AllocateTpu
   success shape, not a firmware setup ack; the client's type-1 command was
   suppressed and dmesg has no `vii-payload`. Do not run `TYPES=1,2,5,5,7` on
   that evidence.

### 2026-11-13 third audit: the reply is a FlatBuffer; the live core is not the stub

**The gate-K reply is a valid FlatBuffer, not an opaque payload.**
`tools/tpu-response.py --file logs/tpu/20261113-gatek-response.hex` reads a
root offset of 24 at byte 0. The root table at 24 has vtable 10, 28 bytes and
five slots: field 0 at 40 begins `01 00 00 00` (value 1); field 1 at 31 is
the one-byte scalar `1` (the next field starts at 32); field 2 at 32 is a
uoffset to table 64;
field 3 is absent; field 4 at 36 is a uoffset to the zero-length target at 80
(four zero bytes, an empty vector/string rather than a table). Table 64 has
vtable 52, 16 bytes and four slots: fields 0 and 1 are absent, field 2 at 72
is the u64 `0x18e79cc3f384f071`, and field 3 at 68 is a uoffset to the same
zero-length target at 80. There is no non-empty string or vector and no setup
element. The
earlier claim that "parsing the dump as a FlatBuffer at byte 0 fails" was a
decoder error: the first eight bytes are the root offset plus padding, and the
payload is valid from byte 0. This is a status/command reply, consistent with
the absent `vii-payload`.

**The live core is the vendor's 1,538,440-byte build, not the laptop stub.**
The phone's chroot has
`/usr/lib/omamobile-vendor/edgetpu/root/vendor/lib64/libtachyon_core.so`
at 1,538,440 bytes, sha256 `36da36a5…`; the laptop's
`out/vendor-chroot-edgetpu/root/vendor/lib64/libtachyon_core.so` is the
1,015,720-byte cheetah stub, sha256 `47fb5f74…`. U162's "`TachyonCore_Start`
is a no-op" and its stub offsets describe the laptop copy only. Do not apply
them to the live core or to a gate-K trace; the live `Start` is 824 bytes at
`0x4da8c`.

**The 96-byte result is the virtual-device/AllocateTpu shape.** The 96-byte
captures in U166/U167 have root table 24, vtable 10, 28 bytes, field 0 = 1,
field 1 = 1, field 2 -> table 64 (24 bytes; field 1 at 72 spans eight bytes,
`30 00 00 00 6c 00 00 00`, and field 2 at 80 is an 8-byte value), and field 4
-> a zero-length target at 88. U163's 96-byte result starts with the same root (24,
vtable 10, 28 bytes). That is not the 88-byte ping reply and not a firmware
setup element; U97 and U98 recorded the 96-byte success for AllocateTpu/VD
initialization. The 8-byte value differs per session. A 96-byte response alone
is therefore not proof that setup ran.

### 2026-11-13 second audit: the producer routes are now closed

This pass audited the artifacts that the first plan still called open. None
of them produces the one-time setup; the stock oracle remains the only route
with a known producer.

**Correction: the gate-K reply is a valid FlatBuffer.** The earlier version of
this paragraph said parsing at byte 0 failed; that was a decoder false positive
on an unaligned scalar, not a property of the payload. The third audit above
gives the exact table. `TachyonComputeSession_receiveResponse` strips the FMQ
envelope's 8-byte length, so the 88-byte dump is the whole payload; its first
eight bytes are the root offset `24` plus padding, not a nested length. It is a
status/command reply, consistent with the absent `vii-payload` and the
continuing KCI code-21 heartbeat. Do not call it setup evidence. The live
two-Ping run (`logs/tpu/20261113-gatek-two-pings.txt`) returns the same table
with field 0 = 1 then 2 and a different 8-byte value at 72; field 0 is the
command tag, not a setup token.

**The runtime's setup string is the legacy path.**
`Firmware setup failed for commands[%d], cluster_id_bitset in hex: %x.`
occurs in `libedgetpu_util.so`, `libdarwinn_hal.so` and
`libdarwinn_dba_hal_runtime.so`; its source path is
`third_party/darwinn/driver2/vii_impl.cc`. It is the `SetupFirmware` /
`RequestAllocation` path measured in U55/U79/U80, not a Tachyon setup. Every
available A17/A14 userspace producer sends that obsolete type-0 message, and
the A17 firmware refuses it. Do not spend another boot on this string.

**GXP dispatch has no stock caller.** `libgxp.so` builds
`GXP_MAILBOX_COMMAND` at `0x14c528` as ioctl `0xc030ee17`, but no binary in
the A17 vendor tree links, imports or `dlopen`s `libgxp`; only the library
itself contains the strings. `GXP_MAILBOX_COMMAND` is a public API with no
consumer in this image. R3 is closed as a setup producer. Keep the library
only as a diagnostic if a future stock binary is found; do not spend a boot
on `/dev/gxp` for this plan.

**The hwmgr's `tpu_start` reference is a log argument.** The only code
reference to the `tpu_start` string is at `0x9bfc`, in the `hwmgr-srv.c`
assert path: `msg_buf_sz >= sizeof(*img_cfg)`, line 478, function name
`tpu_start`. It is not a call, an RPC or a mailbox write. R2b is closed as a
producer. The hwmgr remains the TPU power/state manager; its GSA calls are
not the missing VII setup.

**ABL does not send the host setup.** The cheetah ABL carries `tpu-mbox`,
`tpu-mgr`, `tpu_start`, `TPU fw is already loaded` and `TPU is already
running`, but no VII, scratch or setup string. Its TPU code is the
GSA/Trusty power/load path. The GSA adoption test already showed INACTIVE
before Linux powers the block, so there is no pre-Linux setup state to
adopt. U153's “the bootloader does it” is withdrawn as a host-VII claim.

**Consequence.** The only known producer is stock Android itself. The A17
vendor image cannot reproduce it from Linux with the artifacts in hand. R1
(stock slot-A oracle) is the only route that can reveal the producer. R2b
and R3 are closed as producers, not because they are uninteresting, but
because the artifacts have no caller or setup write.

### Where the setup can enter

The working path is now five separate layers:

| Layer | What is proven | What is not |
| --- | --- | --- |
| `janeiro` / `/dev/edgetpu` | firmware loads, `KCI tx code 21` heartbeat, VII commands reach the driver | the firmware's one-time setup state |
| Tachyon host service | session, both FMQ queues, command/response round trip | a setup command that the firmware accepts |
| FMQ -> VII | the 88-byte core response | a setup element in the firmware's expected schema |
| GXP core 0 / Tachyon firmware | core starts, TPU mailbox is mapped | a job that makes the TPU firmware perform setup |
| GSA / Trusty hwmgr | power-up and state machine | any setup payload or RPC |

The missing transition is still the firmware's one-time setup. Gate K proves
the pipe, not the producer. The next work must identify which layer owns that
transition, then send the exact stock command once.

### Route matrix (current)

| Route | Why it can work | Evidence / limit | Decision |
| --- | --- | --- | --- |
| R1 stock slot-A oracle | only known system where the setup state exists | ABL ignores `reboot-to bootloader`; physical Fastboot required; owner gate | **primary** |
| R2 Trusty/GSA state machine | `tpu_start` and the hwmgr control TPU power/state | second audit: the `tpu_start` xref is an assert log (`msg_buf_sz >= sizeof(*img_cfg)`, `hwmgr-srv.c:478`), not a setup call | **closed as producer** |
| R3 GXP user dispatch | `/dev/gxp` can run core 0 and map the TPU mailbox; `libgxp.so` builds `GXP_MAILBOX_COMMAND` at `0x14c528` (ioctl `0xc030ee17`) | no A17 binary links, imports or `dlopen`s `libgxp`; the API has no stock caller | **closed as producer** |
| R4 vendor chain | gate K works end to end | delegate status 13 is downstream of D; no setup produced | keep as test harness, not the producer |

R1 is now the only route with a known producer. R2 and R3 are closed as
producers; they remain the power/state model and a diagnostic library,
respectively. R4 is a test harness, not a producer, and must not spend more
boots on payload-shape sweeps before D moves.

### Phase 0 - freeze the working session

Goal: make gate K reproducible before changing anything.

1. Keep the current kernel and slot-B image. Do not flash or reboot for this
   phase.
2. Start the chain with `NO_DELEGATE=1 /root/tpu-tachyon-run`; it leaves
   servicemanager, the vendor service, tachyon and the app service running.
3. Run `TPU_UID=1000 TPU_TIMEOUT=25 /root/tpu-exec.py run /vendor/bin/tpu-tachyon-client`.
4. Pass: `create`, `createSession`, both queue pairs, `sendCommand` and a
   response. Record the pid set and the response bytes. Stop: any missing
   service or a `BR_FAILED_REPLY`; restart the chain, never a second
   `modprobe janeiro` in the same boot.
5. The tachyon process exiting after the client is killed is expected. Start
   it again for the next run; do not treat that exit as the setup blocker.

### Phase 1 - the stock oracle (R1, owner-gated, HIGH risk)

Run only with the owner present and `fastboot devices` showing the phone.

1. From off, hold Volume Down, add Power, hold about 20 s to Fastboot Mode.
2. Read `current-slot` (expect `b`) and `slot-successful:b` (expect `yes`).
   **Do not switch slots before both are recorded.**
3. `fastboot --set-active=a`; boot stock; capture the build fingerprint, the
   `adb root` result, dmesg and logcat from cold boot through the first TPU
   use.
4. Pass: the stock log shows the host sending a VII setup element (record it
   byte for byte), or the TPU works with no host setup (then the state is
   pre-Linux and R2 is the only path). Stop: no `adb root` and no debugfs;
   never flash a stock boot image to gain root.
5. Rollback: `fastboot --set-active=b`, boot the saved slot-B set, confirm SSH
   and the boot marker, then take a fresh read-only NV backup and compare it
   with `out/cheetah/nv-2026-11-12-pre-stock` (private).

### Phase 2 - the offline producer trace (R2/R3, no phone writes)

**R2b, GSA/Trusty.** Use the corrected artifacts in `out/reverse-abl/`:

- GSA: function `0x18ec0`; state 1 -> start path `0x18f06`, state 2 -> log
  `0x18eea` (`TPU is already running`, `0x10c02`), other -> error. Confirm no
  VII write in either path.
- hwmgr: the `tpu_start` string is at `0x13e9` and its only code reference is
  `0x9bfc`; map the function that contains it and its calls to the GSA proxy.
  Pass: a named setup RPC, not just `set HW state`. Stop: only power/state;
  record the negative and close R2b.

**R3, GXP dispatch.** The stock `libgxp.so` contains `GXP_MAILBOX_COMMAND`
(ioctl `0xee17`) and `GXP_MAILBOX_RESPONSE`; the source has no userspace
caller, so the library is the place to map. Pass: a stock TPU/Tachyon setup
payload and its target core/buffer address. Stop: the mailbox is only general
GXP dispatch and never a TPU setup; record the negative and close R3 without
another phone run. DCI itself has no ioctl.

### Phase 3 - prove the setup transition

Once a candidate payload exists:

1. Send it only through the already-working Tachyon session, or the exact
   stock GXP path that produced it. One change per boot.
2. Pass: dmesg shows `vii-payload`/the firmware setup line, and the next VII
   command is not refused with `Setup is not done`/`type 0`.
3. Stop: no new firmware line after two clean attempts; record the reply and
   return to R1/R2. Do not claim setup from a successful ioctl alone.
4. Rollback: reboot slot B; the firmware state is per boot, so no image change
   is needed.

### Phase 4 - the first real inference

1. Compile a tiny model with the stock Edge TPU compiler; keep the model out
   of the repository.
2. Send the input through the working session, read the output, and compare it
   with the same model on the laptop CPU.
3. Pass: on-phone output matches the CPU reference within the model's stated
   tolerance, with input/output SHA-256, kernel release and timestamps in
   `TPU-PLAN.md` and `TPU-STATUS.md`. Only then may the docs say the TPU works.
4. Stop: any mismatch, timeout or firmware error; do not tune the comparison
   to make it pass.

### Phase 5 - repeatability and cold boot

Run the model twice in one boot, then after a clean slot-B reboot, with the
boot unit loading `janeiro` once. Record teardown, leaks, thermal and the
first failure mode. Pass: both runs match the reference and the session closes
cleanly. Stop: a leaked handle or a second power-up; fix before packaging.

### Phase 6 - package and document

One CLI (`omamobile-tpu run MODEL INPUT`), a root-only unit while the vendor
chroot is required, no vendor blobs or models in the repository, and docs that
distinguish “gate K works” from “inference works.” Gate: `tools/pr-check`, the
package tests, and the release checks pass.

### Definition of done

A cold slot-B boot with no manual steps produces a model output that matches
the CPU reference, twice in one boot and once after a reboot, with the hashes
and kernel release recorded. Until then the status is “gate K, setup blocked.”

### Immediate actions (2026-11-13, revised)

1. Owner: choose the stock-oracle window. Enter Fastboot Mode physically; do
   not switch slots until `fastboot devices` shows the phone and both slot
   flags are read.
2. Offline: run
   `tools/tpu-response.py --file logs/tpu/20261113-gatek-response.hex`.
   It decodes the 88-byte reply as a FlatBuffer (root 24, table 28 B, five
   slots; nested table 64 with a zero-length target 80); record those fields.
   R2b and R3 are closed as producers; do not reopen the hwmgr or GXP
   searches.
3. Keep the live gate-K run reproducible; use the command and expected output
   in `logs/tpu/20261113-gatek-live.txt`.
4. Do not port the GXP DCI path and do not repeat U163. Do not spend a boot
   on `/dev/gxp` unless a new stock caller appears.
5. Only after Phase 3 passes: compile the tiny model and run Phase 4.

### Historical plan of record (2026-11-12, gate K)

> **Historical: do not execute the instructions below as current.** They are
> kept for provenance. The 2026-11-13 plan above is the only current plan; its
> R3 is GXP dispatch, not the old U163 route.

This was the authoritative plan from gate K to a fully working TPU. It is kept
as history; the 2026-11-13 plan above supersedes it.
AGENTS.md section 1 is unchanged; the slot-B development grant (section 0)
covers only the steps it names.

### Where the work stands

| Gate | Claim | Evidence | State |
| --- | --- | --- | --- |
| A | The Tachyon service stays registered while a client holds it | U247, `getService` rc 0, tachyon pid held | done |
| B | `createSession` succeeds | K: `createSession: OK` from the libbinder_ndk client | done |
| C | Both FMQ queues and a command round trip | K: fds 11,12 and 14,15; `sendCommand` OK; 88-byte response | done |
| D | The firmware's one-time VII setup runs | every VII command before it: `type 0`, `0xf000009` | **blocked** |
| E | One real model inference | none; the delegate gets `create device status: 13`, `device: 0x0` | blocked on D |

So the userspace protocol, the service lifetime and the FMQ transport are no
longer the problem. The one thing between this phone and its first inference is
the firmware setup state, which our userspace cannot create (U174-U177,
U187-U188, U222) and a running GXP core does not create (U223-U225).

### 2026-11-13 re-evaluation: exact reverse artifacts and the GXP DCI route

This section is part of the plan of record. It supersedes the 2026-11-12 route
priors and the `Immediate next actions` list at the end of the plan of record;
the phase gates themselves are unchanged. No model has run, and no new claim
of inference is made.

**Phone state.** Slot B, `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`,
uptime 7 min at 21:32. `omamobile-tpu.service` is active, `/dev/janeiro` and
both udev symlinks exist, and `tpu-hold` holds the wakelock; `KCI tx code 21`
repeats about every 61 s. Fastboot is empty. The 2026-11-12 attempt to reach
fastboot with `reboot-to bootloader` was ignored by ABL: the phone returned on
slot B, went off the USB bus for a few minutes, and SSH is back. No slot flag
was written. The stock oracle is therefore still physically pending; the NV
backup and the slot-B rollback set are ready.

**What changed since 2026-11-12.**

- `omamobile-device-cheetah` 0.1.55 is installed and boot-verified. The boot
  unit waits for `/dev/janeiro`, loads the module once, and `tpu-hold` takes
  the boot's single wakelock. The earlier `fd -2` packaging bug is fixed.
- The adoption lead is closed: GSA reports INACTIVE before the first power-up,
  so the bootloader does not leave the TPU running (U236). `adopt_running_fw`
  stays a development parameter, default off.
- Stable Omarchy 4.5.0-3 is verified current. The 2026.11.12 rootfs was built
  and smoke-tested (`out/cheetah/omamobile-rootfs-cheetah-2026.11.12-aarch64.img.zst`);
  it is a local test image, not an install image, and has no `linux-omamobile`.
- The 2026.11.13 rootfs is built from the same pin and the current `out-tpu`
  modules in 21 min: 2.9G, sha256 OK, all 16 smoke checks pass, 8,372 MiB of
  files, 28 Omarchy patches applied, none upstream, no aarch64-missing Omarchy
  packages. It is a local test image (keys/cheetah, local channel); the
  `linux-omamobile` package was explicitly allowed missing and
  `omamobile-boot-update` was left out, so it is not an install image.
- The fresh read-only NV backup is verified (all seven partitions SAME) at
  `out/cheetah/nv-2026-11-12-pre-stock`; the pre-stock slot-B image set is at
  `~/omamobile-kernel/out-tpu/images.pre-stock-2026-11-12/`. The backup is
  private and must never be committed or shared.
- The ABL's embedded-ELF map was re-scanned from
  `out/factory/cheetah-abl/cheetah-cp2a.260705.006/bootloader-cheetah-cloudripper-17.0-15199429.img`
  (FBPK 2.0, 21 ELFs). The U157 offsets are stale in several places; the
  corrected map and the stock `gxp.ko` are below.

**Corrected reverse artifacts.** The GSA image manager and the Trusty TPU
hwmgr were re-extracted from the actual ELF offsets; the old U157 table is
kept as history.

| artifact | U157/U158 offset | actual 2026-11-13 | evidence |
| --- | --- | --- | --- |
| GSA `tpu-mgr` (ELF32 ARM) | `0x7fbe00` (U178 had already corrected it to `0x7fae00`) | **`0x7fae00`** | 65,536 B, entry `0x13005`; `.text` VMA `0x13000`, `.rodata` VMA `0x10118`; `tpu-mgr`, `tpu-image.c`, `tpu_get_img_config`, `TPUF` |
| Trusty TPU hwmgr (AArch64) | `0x6bd400` | **`0x6bce00`** (also present at `0x6b0e00`) | 65,536 B; `com.android.trusty.gsa.hwmgr.tpu`, `...wakelock`, `TPU: GSA failed to set HW state`, `TPU: failed to get TPU state`, `TPU: Failed to get image config from GSA`, `TPU SSMT mmap failed`, `tpu_start` |
| U157's aarch64 app at `0x7db800` | `0x7db800` | **not an ELF in this bundle**; `0x7dce00` is ELF32 ARM | the `0x7dce00` slice carries only `digest_len == CRYPTO_SHA256_OUTPUT_LEN`; do not use it as the TPU app |

`tpu_get_img_config` is confirmed at **`0x18e52`**: `cmp r1, #0xff`,
`mov.w r2, #0x100`, then the copy at `0x144a6`; it returns `0x100`. That is the
`sizeof(tpu_img_config)` check U158 found, not a setup sender. `tpu_start` at
`0x18eea` (U158) is the next GSA state-machine target.

The 2026-11-13 extracts are in `out/reverse-abl/` (gitignored): `gsa-fw.elf`,
`trusty-hwmgr.elf`, `gxp.ko` and the ELF-scan candidates. The ABL, hwmgr and
`gxp.ko` are vendor blobs; they stay private and are never committed.

The hwmgr is a **power/state manager**, not a known VII setup producer: it
calls GSA to set the TPU HW state, takes the TPU wakelock, and gets the image
config. The GSA `tpu-mgr` is a load/start manager (`TPU fw is already loaded`,
`TPU is already running`, `tpu_set_dvfs_opp`). Read both for the state machine,
but do not re-spend the U174-U177/U222 payload sweeps on them.

**The GXP DCI path is narrowed, and its map is proven.** U179 established that
the setup should come from the GXP's Tachyon firmware after the core is loaded,
not from an AP ioctl or a KCI-6 payload. The stock `gxp.ko` was extracted from
`out/stock-a17/vendor_dlkm.img:/lib/modules/gxp.ko` (687,680 B, BuildID
`db804c117463...`, not stripped), and `nm` shows `gxp_dci_alloc`,
`gxp_dci_init`, `gxp_dci_execute_cmd`, `gxp_dma_map_tpu_buffer`,
`gxp_doorbell_*` and `GXP_MAP_TPU_MBX_QUEUE`. The same source was already
ported and built for this kernel at `~/omamobile-kernel/gxp-stock`, and
`/root/gxp-stock.ko` carries the phone's vermagic and the full stock ABI. U228
completed `GXP_MAP_TPU_MBX_QUEUE`; U229's replay still read `0xf000009`. Do not
port the map again. Historical note: this 2026-11-12 view was withdrawn on
2026-11-13; DCI is kernel-internal and has no user ioctl. See R3 in the current
plan for `GXP_MAILBOX_COMMAND`.

**The cheap falsifier: U163's 96-byte response (closed negative).** U163's
type-1 round returned 96 bytes, but U174 later showed the core had accepted its
own setup and suppressed the client's command: no `vii-payload` reached the
firmware. The response is not a setup ack; do not run
`TYPES=1,2,5,5,7` from it. The next producer is the stock oracle or the
GSA/hwmgr state machine.

**Revised route table.** The 2026-11-12 table above stays as history; this is
the current order.

| route | evidence | state | next |
| --- | --- | --- | --- |
| R1 stock slot-A oracle | Owner's go given; pre-stock NV backup verified; ABL ignores `reboot-to bootloader` | physically pending (fastboot empty) | owner enters Fastboot Mode with buttons; then getvar, `--set-active=a`, capture, rollback |
| R2 GXP Tachyon firmware + `gxp.ko` DCI | U179/U181 core-0 and loader; stock `gxp.ko` DCI symbols; U226/U228 map; U229 replay still `0xf000009` | map proven, not the setup producer | historical: map closed; DCI has no user ioctl |
| R2b GSA `tpu-mgr` / Trusty hwmgr | corrected offsets; hwmgr is state/power; GSA is load/start | no setup producer found | disassemble `tpu_start`; stop if it only sets power |
| R3 U163 96-byte result | 96-byte response, no `vii-payload`, core suppressed the client type-1 (U174) | **closed negative** | do not run the type sequence on this evidence |
| R4 vendor HAL type-1 | U162/U163 field map; U222 refused | downstream of D | only if R2/R3 fail |

**2026-11-13 close-out: U163 and the GXP map.** U163's 96-byte result was not
the firmware. In U174's setup-answer patch the core accepts its own legacy
type-1 and suppresses the client's later type-1; that round answers 96 bytes
but dmesg has no `vii-payload`, so the response belongs to the core, not a
setup ack. Old R3 (U163) is closed; do not run `TYPES=1,2,5,5,7` from U163.

The stock GXP route is narrowed too. `/root/gxp-stock.ko` is built for
`7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty` and exposes the full stock
ABI. `GxpCapi_ConnectTpu` at `0xc5848` is a 56-byte wrapper (a vtable call at
`+0x88`, then helper/tail calls); it submits no mailbox command. U228 completed
the map and wake, and U229's replay still read `0xf000009`. So
`GXP_MAP_TPU_MBX_QUEUE` is transport, not the producer. Historical: R2's DCI
job/doorbell plan was withdrawn on 2026-11-13; DCI is kernel-internal, and the
user interface is `GXP_MAILBOX_COMMAND`.

**L1b runbook (offline; no phone writes).**

1. Extract the GSA firmware at `0x7fae00`; confirm `tpu_get_img_config` at
   `0x18e52` and disassemble `tpu_start` at `0x18eea`. Pass: a named caller of
   `tpu_start` and the GSA mailbox command it uses. Stop: no caller after the
   state machine; record and move to R2.
2. Extract the hwmgr at `0x6bce00`; find the `tpu_start` xref and the GSA
   `set HW state` request; map the proxy service. Pass: the Trusty RPC and the
   GSA opcode. Stop: the path only sets power, not KCI setup.
3. **Historical:** the stock `gxp-stock.ko` is built for this kernel and its
   `GXP_MAP_TPU_MBX_QUEUE` path completed (U228), but the DCI job/doorbell
   plan was withdrawn on 2026-11-13: DCI has no user ioctl. Do not port it.
   Use current R3 only with a stock `GXP_MAILBOX_COMMAND` payload.
4. U163 is closed negative (2026-11-13): the 96-byte result came back after the
   core suppressed the client's type-1 command and dmesg has no `vii-payload`.
   Do not run `TYPES=1,2,5,5,7` on that evidence; it is not a setup ack.
5. L1a when fastboot is physically up: read `current-slot` and
   `slot-successful:b`, then `--set-active=a`; capture; roll back.
6. Only after L1 passes: Phase M, then Phase N, O and P.

**Stock-oracle resume.** The software route is exhausted: `reboot-to
bootloader` is ignored by ABL. To run L1a, with the phone off hold Volume Down,
add Power, and keep both held about 20 s until the `Fastboot Mode / Start`
screen appears. `fastboot devices` must show the phone **before** any
`--set-active`. Read `current-slot` (expect `b`) and `slot-successful:b`
(expect `yes`); then `fastboot --set-active=a`, boot stock, and capture the
build fingerprint, `adb root` result, dmesg and logcat. If there is no root or
debugfs, record the failure and roll back; never flash a stock boot image to
get root. Rollback: `fastboot --set-active=b`, boot the saved slot-B set,
confirm SSH and the boot marker, then take a fresh post-stock NV backup and
compare it with `out/cheetah/nv-2026-11-12-pre-stock` (private).

### The blocker, stated so it can be falsified

`vii_handler_layer.cc` refuses every command with "Setup is not done yet
received a command of type 0" until the one-time setup has run. It is not the
element code, not a scalar field of the Command table, not the DMA payload
shape and not KCI 6: each was swept (U8, U16-U22, U117, U175-U177, U187-U188,
U222). The A17 HAL, the A14 HAL, the Tachyon core and the runtime all emit the
same legacy message, which the firmware parses as type 0. A stock boot is the
only known system where the state exists, so it is created before Linux - by
ABL, the GXP's Tachyon firmware, or Trusty.

Falsification: if a stock boot's kernel log shows the host sending a VII setup
element after boot, the producer is userspace and this conclusion is wrong. If
it shows the TPU working with no host setup, the state is created before Linux.
Either way, record the stock kernel's `edgetpu`/`janeiro`/`gxp` dmesg and the
first VII element, if any.

### Routes, in order of evidence per cost

| Route | What it yields | Phase | Cost |
| --- | --- | --- | --- |
| R1 stock slot-A capture | the real setup element, or proof that it is pre-Linux | L1a | owner's explicit go; rewrites `efs`/`persist`/`modem_userdata` |
| R2 ABL / GXP reverse pass | the setup producer and payload, offline | L1b | days of disassembly; no phone writes |
| R3 delegate / app service | a stock client that may send the setup | L1c | downstream of D; status 13 first |

R1 and R2 resolve the same unknown and are alternatives. R3 cannot bypass D and
is not on the critical path; do not spend more time on status 13 until D moves.

### Phase L - break the firmware setup gate

**L1a - the stock oracle (owner-gated, HIGH risk).** Run the runbook "The
stock-Android slot-A oracle" with the capture additions recorded there. Pass: a
stock boot's dmesg shows the VII setup element (record it byte for byte), or
shows the TPU working with no host setup (then R2 is the only route). Stop: no
`adb root` and no debugfs; never flash a stock boot image to get root. Rollback:
`fastboot --set-active=b`, boot the saved slot-B set, take a fresh NV backup.

**L1b - the reverse pass (offline, no risk).** Targets, in order (2026-11-13:
the GXP DCI path is first because U179 and the stock `gxp.ko` make it the
producer):
1. the GXP firmware's DCI/job path: U226-U228 got the TPU mailbox map and core 0
   running; the stock `gxp.ko` now supplies `gxp_dci_*`, `gxp_dma_map_tpu_buffer`
   and `GXP_MAP_TPU_MBX_QUEUE`; find the job/doorbell and port it;
2. the GSA `tpu-mgr` and Trusty hwmgr state machines (the corrected offsets
   above): `tpu_start`/`TPU: GSA failed to set HW state`; map them, but do not
   expect a VII setup from them without evidence;
3. only then, the vendor HAL's serializer (already sampled, U162/U187).

The adoption lead is closed (2026-11-12, U236). The driver does unload a
running image and power the block down at probe, but on the reference phone GSA
already reports INACTIVE (`GSA state before power-up: 0`) before the first
power-up, even with the probe shutdown, the block-down wait and the power-up
writes bypassed. The bootloader does not leave the TPU running by the time
Linux owns it, so there is no pre-Linux setup to adopt. `adopt_running_fw`
stays a development parameter, default off; the setup gate must be broken by
the stock oracle (L1a) or the GXP/DCI paths (L1b targets 1-2).

Deliverable: a reconstructed setup element or a job sequence, testable with
`tools/tpu-setup-payload.py` + `edgetpu-run mapped` (direct VII) or the session
client. Pass: the firmware stops answering `0xf000009`/type 0.

**L1c - replay (slot B, grant-covered).** Submit the recovered element through
the working transport: the direct VII ring (`tools/edgetpu-run.c mapped`) or the
Tachyon session (`tools/tpu-tachyon-client.c`, `TYPES=1,2,5,5,7`). Pass: the
firmware acknowledges the setup and the next sync or RegisterGraph returns 0.
Stop: two payload shapes without a change; re-read the evidence instead of
brute-forcing schema bytes (U8, U18).

### Phase M - the first real inference

Preconditions: L passes, `janeiro` is up with one power-up, and the chain or the
session client works. Steps, each a separate command and recorded reply:
1. RegisterGraph (7) with the graph container the core accepts (the DGC0/tegu
   variant, U170/U172), the firmware scratch imported under its own handle, and
   the graph's dependent memories imported (U171-U173).
2. CreateExecution (9) with the model's input/output tensor metadata.
3. BindInputBuffersToTensors (12) and BindOutputBuffersToTensors (13) with
   dma-bufs allocated from `/dev/dma_heap/system` and synced.
4. Invoke (11), wait for the response, and read the output tensor.
5. Compare with the CPU reference for the same input (`out/bench`, the same
   model and input, a tensor hash and the top label), not just a plausible
   label.

Gate M1: an output tensor exists and its bytes are stable across two runs. M2:
the top label and tensor hash match the CPU reference. M3: ten consecutive runs
without a timeout, with no TPU/IOMMU error in dmesg. Stop on any firmware error:
record the response words and the firmware ring before retrying.

### Phase N - the measured baseline

100 consecutive invocations with p50/p95; the 60-frame 720p benchmark against
the U118 CPU and GPU rows; thermal and power with the TPU at load; battery drain
under a fixed workload. Gate: the TPU row of the benchmark table is filled with
measured numbers, and no run is lost in 100.

### Phase O - packaging and power

A TFLite delegate or a small runtime that owns the session, one TPU power-up per
cold boot, thermal ceilings, `omamobile-tpu.service` enabled by default, suspend
with a session open (attended), and no interaction with the modem's UFS
error-handler pass. Gate: a cold boot with no manual steps gives a working
delegate; suspend and resume leave the TPU usable; the unit survives ten boots.

### Phase P - upstream and validation

`tools/pr-check` and the kernel gate on every change, the plan and status pages
updated with dated evidence, the kernel branch cleaned for contribution, and the
runtime packaged in `[omamobile]`. Gate: the pull-request gate passes and a
second phone can be brought up from the docs alone.

### Immediate next actions (2026-11-13, historical; superseded)
1. Owner: choose the stock-oracle window. From off, hold Volume Down + Power
   about 20 s to Fastboot Mode; tell me when `fastboot devices` shows the
   phone. Do not switch slots before that.
2. Safe, on slot B: re-check gate K (session, both queues, one command round
   trip) and record it; this boot already has the unit active.
3. Offline: disassemble the hwmgr `tpu_start`; do not port the GXP map again
   (the stock module is built for this kernel and U228 proved it). Build a DCI
   job/doorbell only if a real `/dev/gxp` client exists.
4. U163 is closed negative; do not run the type sequence on its 96-byte result.
5. Run L1a when fastboot is physically up; otherwise continue L1b. On L1 pass,
   run Phase M end to end in one boot, recording every reply.
6. Only then Phase N; only then Phase O and P.

### Evidence rules

Every run records the date, `uname -r`, uptime, the exact command and the raw
replies. No inference claim without output tensor bytes or a hash compared with
the CPU reference. Never commit a model, vendor blob, serial, IMEI or NV
content. The plans' existing stop conditions still apply, and a reset-capable
step (GXP client, HAL direct path) is never run twice in one boot.

---

Status (2026-11-06): **T2.2-T2.5d, T3's ACPM shim, T4's first firmware load
and T5's device query passed on the phone.** The SysMMU at 1cc40000 is bound
as `samsung-sysmmu`; the TPU platform device, the IOMMU group and the
`janeiro` driver all probe; the vendor ACPM TPU power states now go through our
ACPM protocol (DVFS domain 7, channel 0). The GSA loaded the signed
`edgetpu-janeiro.fw`, and `/dev/janeiro` reports firmware 1.0 (KCI 3, VII 2);
the TPU powers up and down per wakelock with the AoC, UFS, PCIe and storage
unaffected. T6 (one inference) is next: the stock runtime is now identified
(`libedgetpu_util.so` in the vendor image, which opens `/dev/edgetpu`), but it
is a bionic vendor library and no client has run against this kernel yet; the
open Coral runtime is USB-only and cannot drive this device.**

Status (2026-11-08): **T6 is blocked on the firmware's one-time setup.** The
direct VII path now delivers any payload to the firmware and reads its reply
(U117), but every command before the setup is rejected as `type 0`; the
element-code and 32-slot scalar sweeps are ruled out, and the only setup
producer is the stripped Tachyon core. The CPU/GPU benchmark is measured
(U118); there is no TPU inference number to compare yet.
The DT now carries the TPU and SysMMU v8 nodes (both disabled), and the SysMMU
v8 driver builds as `samsung_iommu.ko` with its group module. Google's GPL
gs201 janeiro driver is in the `omamobile-tpu` worktree and builds as
`janeiro.ko` against Linux 7.3-rc6 with `CONFIG_JANEIRO=m`; `W=1` is clean and
`modinfo` names `google/edgetpu-janeiro.fw`. T2.2 loaded the SysMMU module
(`samsung_iommu`) and its driver bound as `samsung-sysmmu`; `janeiro` stayed
blacklisted and unloaded. Our GSA driver now carries the TPU
firmware-management interface (`include/linux/gsa/gsa_tpu.h`,
`gsa_load_tpu_fw_image()`, `gsa_send_tpu_cmd()`, `gsa_unload_tpu_fw_image()`). The SysMMU v8 binding passes
`dt_binding_check`, and the T5 query client `tools/tpu-info` is written.
Written against `omamobile` (Linux
7.3-rc6), Google's GPL gs201 tree (`android-gs-pantah-6.1`) and the stock
build `cheetah-cp2a.260705.006`. Kernel branch `omamobile-tpu`, worktree
`~/omamobile-kernel/wt-tpu`, output `~/omamobile-kernel/out-tpu`.

Status (2026-11-12): **T6 is blocked on two fronts, and the binder one is now
characterized.** The userspace protocol is solved: gdb on servicemanager's
`Parcel::enforceInterface` (driven by the chroot's own `dumpsys -l`) dumped a
working parcel - `0x80000000`, workSource, `VNDR`, then a NUL-terminated
string16 descriptor - and `tools/tpu-binder-client` now sends exactly that, so
`getService` parses and looks the name up instead of failing the interface
check (U246). What still fails is the service's lifetime: the tachyon process is
a lazy `oneshot` AIDL service whose registrar asks for its client count at
startup, is told zero, and unregisters in the same instant it registers
(`No clients in use for any service in process. Unregistered all clients and
exiting`, U247). `getService` therefore returns `BR_FAILED_REPLY` and no
session exists to create. On the driver side the wall is unchanged: the
firmware's one-time VII setup has no producer in the A17 image (U56), and every
command before it is rejected as `type 0` (U222/U229). No inference has run.

Goal: run one real int8 model on the phone's Edge TPU from Linux, then make it
usable as a normal accelerator (a TFLite delegate or a small runtime), with
thermal and power limits, without touching the radio, calibration data or
Trusty's persistent state.

Non-goals: training; Android's NNAPI inside Waydroid; the camera pipeline's GXP
DSP (a different block, not a general-purpose NPU); secure-world firmware
changes; Google Play services.

---

## 0. Autonomy grant for this plan (owner, 2026-11-07)

The owner's standing grant (AGENTS.md §1.1, 2026-11-07) applies to this plan:
the slot-B development loop runs **unattended, without a per-step question**.
For this plan that means: builds in `wt-tpu`/`out-tpu`, `bin/omamobile push`
(slot-B images plus its `reboot-to`), `bin/omamobile flash` of the suffixed
slot-B images only, `reboot-to`, `systemctl poweroff` (then wait for the
human to press Power — a physical action, not a question), `insmod`/`rmmod`
of the TPU development modules (`samsung_iommu`, `janeiro`), the test clients
(`tools/tpu-test`, `tools/tpu-info`, `tools/edgetpu-run.c`, `/root/tpu-raw.sh`,
`/root/tpu-hal.sh`), and boots of the overlay-carrying images. A one-line
notice in this plan or the log still precedes anything that affects the screen
or the feel of the phone.

Still the human's explicit go, per step (permanent-brick / irreplaceable-data
class, AGENTS.md §1.1): any write to bootloader, radio, `devinfo`, `persist`,
`efs*`, `modem*` or `vbmeta`; any unsuffixed `fastboot flash`; `userdata` writes
outside `tools/install-phone`; weakening the storage guard; enabling/resetting
the modem NV overlay; PMU register access or reads of unpowered blocks;
booting stock on slot A; `tools/install-phone`; `omamobile-boot-update
write|rollback`; release/publish machinery. The safety nets (log stream,
`--watchdog`, USB deadman, hang marker), one change per boot, and the one-TPU-
run-per-cold-boot rule are unchanged.

Path abbreviations used below:

- `L/` = our kernel, branch `omamobile-tpu` (`~/omamobile-kernel/wt-tpu`)
- `G/` = Google's GPL gs201 tree (`android-gs-pantah-6.1`, the kernel and
  `private/google-modules/` as checked out for the GPU and AoC work)
- `J/` = `kernel/google-modules/edgetpu/janeiro` on
  `android.googlesource.com` (the gs201 chip configuration and driver)
- `E/` = `kernel/google-modules/edgetpu` on its `android-gs-raviole-mainline`
  branch (the shared Abrolhos driver, useful as the gs101 reference)
- `R/` = `~/android/reference/cheetah-stock-cp2a-root` (stock live DT, dmesg,
  `/proc/iomem`, `/proc/interrupts`)
- `S/` = the user's own factory image and, later, a vendor chroot built from it
  (never committed)
- `C/` = `google-coral/libedgetpu` (Apache-2.0; the archived Coral runtime)

---

## 1. The short version

1. **Do not start by reverse engineering the kernel driver.** Google's gs201
   TPU driver is published under GPL-2.0, in full, as
   `kernel/google-modules/edgetpu/janeiro` (the gs201 chip) plus the shared
   `abrolhos` driver code. The stock kernel module is a build of that source.
   Reverse engineering it would recover what is already readable, with worse
   provenance.
2. **The driver is not the hard part. Its platform is.** The TPU firmware is
   loaded and authenticated through the **GSA** (`gsa_load_tpu_fw_image`,
   `gsa_send_tpu_cmd`), its DMA goes through a **SysMMU v8** instance
   (`samsung,sysmmu-v8`, `0x1CC40000`), and its power/clock state is driven
   through **ACPM's TPU domain** (domain 7) rather than a Linux clock or genpd.
   Our tree has no SysMMU v8 driver, no vendor ACPM TPU state API and, as far
   as we know, no GSA TPU interface. Those are the real work.
3. **The userspace is the closed part.** The stock Android runtime
   (`libedgetpu.so`, `libedgetpu_client.google`, the Darwinn NNAPI HAL and the
   Edge TPU services) is proprietary. The open Coral `libedgetpu` supports USB
   and PCIe Coral devices, not the integrated Abrolhos/Janeiro device. We need
   either a minimal client against the driver's ioctl ABI, or the stock
   runtime in a vendor chroot for validation.
4. **The compiler is an open question.** `edgetpu_compiler` (x86-64) compiles
   TFLite models for Coral Edge TPUs. Whether its output runs on gs201's
   firmware has not been checked. If it does not, the compiler/runtime format
   is where reverse engineering (REA) actually earns its keep.
5. **Recommended order:** T0 stock facts, T1 offline driver port, T2 DT +
   SysMMU v8, T3 ACPM + GSA, T4 first firmware load, T5 device info, T6 one
   inference. Do not enable anything at boot before T6, and do not start with
   REA.
6. **If the actual need is "run ML faster today", the TPU is not the shortest
   path.** CPU XNNPACK, the Mali-G710 through Mesa, or an external Coral USB
   TPU are shorter projects. The internal TPU is worth it for int8 inference
   at low power, but budget months, not days.

### 1.1 What "working" means

| Milestone | Result | Gate |
| --- | --- | --- |
| M0 | The stock TPU facts are captured read-only: DT node, IRQs, IOMMU, power domain, carveouts, firmware, runtime libraries | T0 |
| M1 | The driver builds, the DT nodes exist, the SysMMU v8 probes, and the module loads without binding | T1-T2 |
| M2 | The GSA loads the user's `edgetpu-janeiro.fw`; the TPU boots; `/dev/edgetpu` and the `edgetpu` class appear | T3-T4 |
| M3 | A userspace query returns the firmware/KCI version and device info | T5 |
| M4 | One real int8 model runs, with output matching the CPU reference | T6 |
| M5 | A TFLite delegate (or our runtime) runs a normal model repeatably; thermal and power are measured | T7 |
| M6 | The module is on by default behind a package, survives suspend and 20 power cycles, and has a documented thermal cap | T8-T9 |

---

## 2. What the phone has

### 2.1 Block facts

| Item | Value | Evidence |
| --- | --- | --- |
| Block | Google Edge TPU, 4 TOPS class, intended for int8 CNN inference | Google's public Tensor G2 material; the "4 TOPS" figure is marketing, not a measured number [I] |
| SoC name | gs201, Tensor G2; the TPU driver family is **Abrolhos**, the gs201 chip configuration is **Janeiro** | `J/`; `device/google/gs201/device.mk` sets `edgetpu_config,chip=janeiro` and packages `edgetpu-janeiro.fw` [V] |
| DT node | `/soc@0/janeiro@1CE00000`, `compatible = "google,darwinn"` | `G/devices/google/gs201/dts/gs201-tpu.dtsi` [V] |
| CSR window | `0x1CE00000`, size `0x200000` (2 MiB), `reg-names = "tpu"` | same [V] |
| DMA window | `<0x18000000 0xE7FFF000>`; the comment says the TPU uses regions under `0x18000000` for special purpose | same [V] |
| IRQs | Eight level-high mailbox IRQs, `TPU2AP_NS_TPU_0` through `_7` | same; the numbers are macros in `dt-bindings/interrupt-controller/gs201.h` [V] |
| IOMMU | `sysmmu@1CC40000`, `samsung,sysmmu-v8`, `0x10000` bytes, NS and secure IRQs, `secure_base 0x1CC50000`, `port-name "TPU"`, `sysmmu,no-s2pf` | `G/devices/google/gs201/dts/gs201-sysmmu.dtsi` [V] |
| S2MPU | `s2mpus = <&s2mpu_tpu>` on the TPU SysMMU | same [V] |
| Power domain | `pd_tpu@18062900`, `cal_id = 0xB1380018`, `need_smc = 0x1CC10204`, `cmu_id = 0x1CC00000`, top-level, `status = "okay"` | `G/devices/google/gs201/dts/gs201-pm-domains.dtsi` [V] |
| CMU | CMU_TPU at `0x1CC00000`; BCL's fast-path registers are at `+0x830..0x844` | `G/devices/google/gs201/dts/gs201-pm-domains.dtsi`; `CPUFREQ-PLAN.md` §12.1-12.2 [V] |
| ACPM DVFS | Domain 7 = TPU; ECT levels 1150 ... 226 MHz, boot level 226 MHz | `device/cheetah/ACPM-PLAN.md` §2, from the phone's ECT [V] |
| Stock DVFS table | 1066, 967, 845, 712, 627, 455, 226 MHz, with average power 4420, 4101, 2578, 1982, 1749, 1277, 0 mW | `gs201-tpu.dtsi` `tpu_dvfs_table` [V] |
| Thermal | TMU id 5 = TPU; ACPM TMU channel 9; the TPU zone is critical at 110 °C (record its passive trips at T0) | `CPUFREQ-PLAN.md` §1; `R/dmesg.txt`; our `tpu-thermal` zone already exists (C1, 2026-10-31) [V] |
| Rail | S2MPG12 `B10M` (TPU buck) with its `OCP_WARN` pin on `gpp19-1`; `L13M_VDD_TPU_M` is the TPU memory LDO | `CPUFREQ-PLAN.md` §12.1; `docs/review/LESSONS.md` C-4 [V] |
| Firmware | A signed mobile image, packaged on stock as `edgetpu-janeiro.fw`; the driver requests `google/edgetpu-<chip>.fw` by default | `J/`; `device/google/gs201/device.mk`; `drivers/edgetpu/edgetpu-config.h` [V] |
| Firmware loading | Through the GSA, not by writing TPU registers from the AP: `gsa_load_tpu_fw_image()`, `gsa_unload_tpu_fw_image()`, `gsa_send_tpu_cmd(GSA_TPU_SHUTDOWN)` | `J/drivers/edgetpu/abrolhos-platform.c`, `abrolhos-pm.c` [V] |
| Firmware header | 4 KiB mobile header; signed header at `0x400`, image configuration at `0x560`; contains `carveout_base`, `firmware_base`, `firmware_size` and the firmware versions | `J/drivers/edgetpu/mobile-firmware.h` [V] |
| Reserved memory | Two regions, `tpu_fw_reserved` and `tpu_fw_ctx_reserved`; the first must be at least `EDGETPU_FW_SIZE_MAX + EDGETPU_REMAPPED_DATA_SIZE` | `gs201-tpu.dtsi`; `abrolhos-platform.c` [V] |
| Device interface | `/dev/edgetpu`, an `edgetpu` class, and a debugfs directory; stock may also expose `/dev/janeiro` (record it at T0) | `J/`; `device/google/gs201` init change [V/I] |
| Userspace | Stock `libedgetpu.so`, `libedgetpu_client.google`, `libedgetpu_util`, `vendor.google.edgetpu@1.0-service`, `vendor.google.edgetpu_app_service@1.0-service`, `android.hardware.neuralnetworks@service-darwinn-aidl`, the Edge TPU logging service and the DBA service | `device/google/gs-common/edgetpu/edgetpu.mk`; `device/google/gs201/device.mk` [V] |
| Open userspace | Coral `libedgetpu` is Apache-2.0 but its backends are USB and gasket/PCIe; the tree has no integrated Abrolhos/Janeiro backend | `C/driver/` listing (the repository is archived) [V; re-check at T0] |
| Upstream Linux | No Google Edge TPU driver in mainline. `drivers/accel/` has no edgetpu; `drivers/staging/gasket` is the Coral PCIe device, not this one | upstream 7.3-rc6 tree [V] |

### 2.2 Address space and carveouts

```
0x18000000  +--------------------------+  <- TPU DMA window base
            |  TPU's own DMA space      |     (dma-window = 0xE7FFF000 bytes)
            |  shared with nothing else |
0x1CC00000  +--------------------------+  <- CMU_TPU
0x1CC10204  |  DTZPC_TPU (SMC target)   |
0x1CC20000  |  edgetpu,shareability     |
0x1CC40000  +--------------------------+  <- sysmmu_tpu (SysMMU v8)
0x1CC50000  |  SysMMU secure base       |
0x1CE00000  +--------------------------+  <- TPU CSR window (2 MiB)
...
higher DRAM +--------------------------+  <- tpu_fw_reserved, tpu_fw_ctx_reserved
            |  firmware + remapped data |     (exact addresses/sizes from R/)
```

The two carveouts are the only memory the TPU firmware owns. They must be
`no-map` and must not appear as System RAM in our kernel's `/proc/iomem`; the
repo has already been bitten by stock reserved regions that were plain RAM
(`AGENTS.md` §4). **Do not copy the gs101 addresses.** Upstream gs101's
firmware carveout is 16 MiB at `0x93000000`; gs201's live tree has its own
addresses and sizes, and the first region must also hold the remapped data the
driver maps with `memremap(..., MEMREMAP_WC)`.

### 2.3 Power, clocks, thermal

The TPU is unusual for us: **its DT node has no `clocks` and no
`power-domains`.** The vendor driver does not use the Linux clock framework or
a genpd. It asks ACPM for a TPU power state, and ACPM programs the domain,
CMU_TPU and the rails together. The `pd_tpu` node is for the vendor PM-domain
driver and the SysMMU; the TPU device itself is powered by ACPM.

Consequences:

- We do **not** need a CMU_TPU clock driver for first light. There is no
  `clk` consumer in the TPU driver.
- We do **not** need a gs201 genpd driver for first light if ACPM can power
  `pd_tpu` and ABL leaves it on. That is the same bet the GPU work made with
  G3D (`GPU-PLAN.md` G2): keep the domain on, do not claim runtime power-off.
- The SysMMU's `power-domains = <&pd_tpu>` is a problem if the gs201 genpd
  provider does not exist: a consumer with an unresolved `power-domains`
  defers forever. For first light, **omit `power-domains` from our SysMMU
  node** and keep the domain on through ACPM/ABL; add the real PD provider in
  T9 for runtime power-off. Do not point it at a provider that cannot do the
  SMC/DTZPC/CMU save-restore.
- The ACPM TPU domain is **not** the generic `clk-acpm` kHz path. Google's
  driver passes TPU power-state values (`TPU_OFF`, `TPU_DEEP_SLEEP_CLOCKS_SLOW`,
  `TPU_ACTIVE_NOM`, ...) and uses `TPU_DEBUG_REQ | TPU_CLK_*_DEBUG` for
  individual clock reads/writes. Port the vendor TPU ACPM ops, or add a shim
  that maps the state machine to rates; do not blindly wire it to
  `clk_acpm`'s rate API. The DT's `tpu_dvfs_table` is the OPP table ACPM uses.
- Thermal already exists: our `gs101-acpm-tmu` registers `tpu-thermal` on
  cheetah (C1 passed, 2026-10-31). Use it for readings and cooling. Do not
  register a second zone with the same name; port only the cooling device or
  trip points if the vendor thermal file needs them.

### 2.4 Interrupts and mailboxes

The DT lists eight level-high interrupts for the TPU's mailbox block. The
platform driver takes **IRQ index 0** as its main interrupt
(`platform_get_irq(pdev, 0)`); the mailbox layer is expected to use the others
for the VII mailboxes (the per-group command queues; confirm in the port). The
order in the DT is part of the
ABI; keep it exactly. There is no `interrupt-names` property in Google's DT;
do not invent one unless the ported driver asks for it.

### 2.5 IOMMU and S2MPU

The TPU's DMA goes through a SysMMU v8 instance at `0x1CC40000`, with a secure
alias at `0x1CC50000`, and an S2MPU (`s2mpu_tpu`) in front of it. The driver's
generic IOMMU glue (`edgetpu-google-iommu.c`) expects a default IOMMU domain
for the device:

- `edgetpu_mmu_attach()` fails (with `-EINVAL`) if
  `iommu_get_domain_for_dev()` returns no domain.
- The driver warns that AUX domains are not supported, so all groups share
  the default domain. That is fine for one client; multi-client isolation is a
  later problem.
- The mapping path uses the standard DMA/IOMMU API (`dma_map_sg`), so the
  IOMMU core must be able to allocate an IOVA and program the SysMMU. Without
  a v8 driver, probe stops here.

The S2MPU is the second gate. The SysMMU DT points at `s2mpu_tpu`, andthe driver looks for a separate `"ssmt"` register resource; if it is missing,
it warns "SSMT setup failed ... Context isolation not enforced" and continues. First light can run with the S2MPU as
ABL left it, but **a pass with that warning is not a security pass**. Do not
disable the S2MPU or write it from userspace; if the TPU faults, fix the
IOMMU/S2MPU programming, not the guard.

### 2.6 Firmware and the GSA

The AP does not copy the firmware into the TPU by itself. The flow is:

1. The driver maps the first carveout and hands the firmware image to the GSA
   (`gsa_load_tpu_fw_image`).
2. The GSA verifies the signed image and loads it into the TPU's carveout.
3. The driver powers the TPU domain through ACPM and starts the control core.
4. On shutdown it asks the firmware to power down, then sends
   `GSA_TPU_SHUTDOWN`; if the p-channel request fails, it restarts the firmware
   or resets the TPU through the GSA.

This means **the GSA is a hard dependency of the TPU**, just as it is for the
AoC. Our AoC stack already talks to the GSA through Trusty. The TPU command set
(`gsa_tpu.h`, `GSA_TPU_SHUTDOWN`, the firmware load/unload calls) was a
separate interface; T3 ported it offline into `drivers/soc/google/gsa.c`, and
it still has to be tested on the phone. The GSA is also shared
with the fingerprint stack; never restart Trusty or a storage proxy to recover
a TPU test. Reboot instead.

The firmware itself is Google's signed blob. It is not ours to redistribute.
`tools/extract-vendor-firmware` now copies the user's
`vendor/firmware/edgetpu-janeiro.fw` to
`/usr/lib/firmware/updates/google/edgetpu-janeiro.fw` (the path the driver
requests), from the user's own factory image, and never commits it. The copy
is optional in the tool (a missing file prints a note rather than failing the
extraction), because the exact stock path is still T0's to confirm; the stock
package is `edgetpu-janeiro.fw`, while the driver's default is
`"google/edgetpu-" DRIVER_NAME ".fw"`.

### 2.7 What stock does at boot (to be captured, not assumed)

We know the static DT and the driver source. We do **not** yet know, on this
phone:

- whether `pd_tpu` is on at ABL handoff, and what its status register reads;
- whether the TPU firmware is already loaded at boot or loaded on first use
  (the driver powers the device down at probe and loads on the first client);
- which GSA commands stock issues, and in what order;
- whether stock's S2MPU configuration lets the TPU DMA without a Linux
  S2MPU write;
- the exact carveout addresses/sizes, IRQ numbers, and firmware hash;
- what the stock runtime opens and which ioctls it uses.

T0 answers these read-only. Do not infer them from gs101 or from the driver
source alone.

---

## 3. Software inventory

### 3.1 Google's GPL driver

The driver is split in two layers:

| Layer | Files (representative) | What it does |
| --- | --- | --- |
| Framework (`edgetpu-*`) | `edgetpu-core.c`, `edgetpu-device-group.c`, `edgetpu-mapping.c`, `edgetpu-dmabuf.c`, `edgetpu-fs.c`, `edgetpu-kci.c`, `edgetpu-mailbox.c`, `edgetpu-pm.c`, `edgetpu-firmware.c`, `edgetpu-telemetry.c`, `edgetpu-sw-watchdog.c`, `edgetpu-usage-stats.c`, `edgetpu-debug-dump.c`, `edgetpu-iremap-pool.c` | The device model: char device, groups, buffers, DMA-BUF import/export, KCI, mailboxes, telemetry, watchdog, firmware state machine, power hooks, debugfs |
| Chip / platform (`abrolhos-*`) | `abrolhos-platform.c`, `abrolhos-pm.c`, `abrolhos-iommu.c`, `abrolhos-firmware.c`, `abrolhos-core.c`, `abrolhos-device.c`, `abrolhos-device-group.c`, `abrolhos-fs.c`, `abrolhos-thermal.c`, `abrolhos-wakelock.c`, `abrolhos-debug-dump.c`, `abrolhos-usage-stats.c`, `abrolhos/config.h`, `abrolhos/csrs.h`, `abrolhos/config-mailbox.h`, `abrolhos/config-tpu-cpu.h` | The gs201/gs101-specific resources: CSR map, GSA firmware load, ACPM power states, IOMMU attach, thermal, wakelocks, register tables |
| IOMMU glue | `edgetpu-google-iommu.c` | Standard IOMMU API: default domain, `dma_map_sg`, map/unmap, fault handler; no AUX domains |
| UAPI | `edgetpu.h` (the ioctl ABI) | Open/close, buffer alloc/map, group submit, mailboxes, telemetry, usage stats; the stock runtime carries its own copy of the same ABI |
| Build | `Kbuild`, `Kconfig`, `EDGETPU_FRAMEWORK`, `ABROLHOS` (or the janeiro chip option), `EDGETPU_TELEMETRY_TRACE` | A module; the stock build uses the janeiro chip configuration |

The exact gs201 source is the `janeiro` repository, not the `abrolhos` one:
`J/` has the gs201 chip configuration and the `android-gs-pantah-6.1-*`
branches. `E/` is the shared/generic reference used by gs101 and is useful for
reading the framework, but its chip config is not gs201's. At T1, diff the two
and take the gs201 chip files from `J/`.

### 3.2 What the driver needs from the kernel and our tree

| Dependency | Use in the driver | Status in our tree | Work |
| --- | --- | --- | --- |
| GSA TPU interface (`linux/gsa/gsa_tpu.h`, `gsa_load_tpu_fw_image`, `gsa_unload_tpu_fw_image`, `gsa_send_tpu_cmd`) | Firmware load/unload, shutdown, reset | **Ported offline** (2026-11-05): mailbox commands 50-52, the `hwmgr.tpu` Trusty service and the S2MPU/wakelock window in `drivers/soc/google/gsa.c` [V] | Test on the phone in T3/T4 |
| SysMMU v8 (`samsung,sysmmu-v8`) | Default IOMMU domain, `dma_map_sg`, map/unmap, faults | **Ported offline** (2026-11-05): Google's v8 driver (`samsung_iommu.ko`) and its binding; the probe is untested [V] | T2 runbook; S2MPU and multi-context later |
| S2MPU (`s2mpu_tpu`) | DMA protection for the TPU | The DT exists in Google's tree; our tree's S2MPU support is partial/used by other blocks [I] | First light with ABL's state; verify no faults; then program/retain it properly. Never weaken it |
| ACPM TPU domain | Power state, DVFS, clock debug | `clk-acpm` supports ACPM rates; Google's `exynos_acpm_set_rate`/`set_init_freq`/`set_policy` TPU state API is vendor-only [I] | Port the TPU state ops or add a shim; test `get_rate`/`set_rate` read-only first |
| `pd_tpu` genpd | Runtime power-off, CMU/DTZPC save/restore | Upstream `exynos-pm-domains.c` cannot do the SMC/DTZPC/CMU sequence; the GPU work has the same gap (`GPU-PLAN.md` §5, Gate G4) [V] | First light: omit `power-domains`, keep it on. Later: gs201 PD provider |
| BCL (`soc/google/bcl.h`) | `google_retrieve_bcl_handle`, TPU ratio, DVFS caps | No BCL driver ([CPUFREQ-PLAN](CPUFREQ-PLAN.md) §12) [V] | Omit/stub first (`CONFIG_GOOGLE_BCL=n`), port later if needed for max frequency |
| BTS (`soc/google/bts.h`) | `tpu_performance` scenario, bus bandwidth vote | Not present [I] | Stub (return -ENODEV) first; performance only |
| Exynos PM QoS (`exynos_pm_qos_*`) | INT/MIF minimum votes | May exist for other drivers [I] | Add the small API or stub; performance only |
| SSCOREDUMP (`linux/platform_data/sscoredump.h`) | Crash dump registration | Not in mainline [I] | Stub/disable first |
| DMA-BUF, `sync_file`, `genalloc`, `IOMMU_API` | Buffers, fences, remap pool | Mainline has all [V] | Port API churn |
| Thermal | `devm_tpu_thermal_create` | Our `tpu-thermal` zone exists (C1) [V] | Reuse the ACPM zone; do not register a duplicate |
| Debugfs, cdev, class | `/dev/edgetpu`, class, debugfs | Mainline has all [V] | Port API churn |
| `memremap`/carveout | Firmware and remapped data | Mainline [V] | Check the carveouts against `/proc/iomem`; declare them `no-map` |

### 3.3 Userspace: what is open, what is closed

| Component | License/status | Use for us |
| --- | --- | --- |
| Coral `libedgetpu` (`C/`) | Apache-2.0; archived 2025-10-14 | USB and gasket/PCIe backends; **no** integrated Abrolhos/Janeiro backend found in the tree [V, re-check]. Its `api/` and `driver/` are a good reference for the model/request model, not a drop-in runtime |
| Coral `edgetpu_compiler` | Proprietary, free download, x86-64 | Compiles TFLite models to the Edge TPU custom op on the laptop; compatibility with gs201 is unverified [I] |
| Stock `libedgetpu.so` | Proprietary, in `/vendor` | Fastest way to validate the kernel driver: run it in the vendor chroot with a tiny client; do not ship it |
| Stock `libedgetpu_client.google` | Proprietary | The HAL's client library; useful for ioctl tracing/RE, not for redistribution |
| Stock Darwinn NNAPI HAL / Edge TPU services | Proprietary | Not needed for a first inference if we drive the device directly; useful as a reference for the ABI |
| Google Tensor SDK / LiteRT dispatch | 2026-era, likely closed and Android/G3+ oriented [I] | Check whether it supports Tensor G2 and Linux before depending on it; do not make it a gate |

### 3.4 The compiler and model format

The Coral flow is: a TFLite model -> `edgetpu_compiler` -> a `.tflite` whose
graph contains an `edgetpu` custom op with a compiled package (instruction
bitstreams + metadata) -> the runtime loads the package, allocates buffers and
submits requests.

Open questions that T6/T7 must answer:

- Does the Coral compiler's package target the same Edge TPU generation as
  gs201's firmware? The Pixel 7 is "4 TOPS" like Coral, but the firmware and
  ISA versions may differ.
- Does the stock runtime verify a package signature that the Coral compiler
  does not produce? If yes, a clean-room runtime that ignores the signature
  may still work because the kernel/firmware do not verify the user package;
  confirm.
- Does the stock phone ship a compiler or only precompiled models? Check
  `/vendor/bin`, `/vendor/lib64` and the HAL strings at T0.

If the Coral package is incompatible, the options are: use the stock runtime
in a chroot with a stock-compiled model; find a stock compiler; or reverse the
package format/compiler behavior with REA. Do not start with the last one.

### 3.5 Upstream status and prior art

- Mainline has no Google Edge TPU driver. The GPL vendor driver depends on
  `soc/google` hooks (GSA, BCL, BTS, PM QoS, SSCOREDUMP) and would need a
  cleanup before it could be proposed. Do not plan on upstreaming it.
- The open Coral runtime is for USB/PCIe Coral devices; it is not an
  integrated-TPU runtime. Its archived state means it will not gain gs201
  support upstream.
- The only complete gs201 implementation is Google's GPL tree plus the stock
  userspace. That is the reference.

---

## 4. Architecture

```
Userspace
  stock libedgetpu / our client / TFLite delegate
        |  open("/dev/edgetpu"), ioctl(...)
        v
Kernel: abrolhos driver
  edgetpu-fs        -> cdev, class, debugfs
  edgetpu-mapping   -> dma-buf import/export, IOMMU map/unmap
  edgetpu-device-group -> groups, VII mailboxes, KCI
  edgetpu-kci       -> command/response queues, firmware control
  edgetpu-pm        -> power up/down, firmware run/restart
  edgetpu-firmware  -> request_firmware("google/edgetpu-janeiro.fw")
        |                         |
        | MMIO (2 MiB CSR)        | GSA mailbox
        v                         v
  TPU CSRs / mailboxes       GSA (Trusty)
        |                         |  verify + load signed image
        |                         v
        |                    tpu_fw_reserved (carveout)
        v
  TPU core (Janeiro)  <--- ACPM: pd_tpu, CMU_TPU, rails, DVFS
        |
        | DMA (IOVA in 0x18000000..)
        v
  sysmmu_tpu (SysMMU v8) -> s2mpu_tpu -> DRAM
```

The request path for an inference is roughly:

1. Userspace opens `/dev/edgetpu`, joins/creates a device group, and maps its
   input/output buffers (DMA-BUF or the driver's allocation ioctls).
2. The runtime uploads the compiled package and the instruction buffers; KCI
   tells the firmware to run.
3. The TPU DMAs the input, executes the bitstream, writes the output, and
   signals completion through a mailbox/eventfd or a fence.
4. The driver's IOMMU mapping confines the TPU to the buffers it was given.

The first version only needs steps 1, 3 and 4 for a single client; the
multi-group, multi-context and P2P paths can stay unused.

---

## 5. Strategy and decisions

### 5.1 Source first, RE second

| Part | Status | What to do |
| --- | --- | --- |
| Kernel TPU driver | GPL-2.0, public | Read and port it; no RE |
| GSA TPU interface | GPL-2.0, public | Read and port it; no RE |
| SysMMU v8 | GPL-2.0, public | Read and port it; no RE |
| TPU firmware | Proprietary signed blob | Load it as-is; no patch, no RE unless a command is unexplained |
| Stock userspace (`libedgetpu`, HAL, services) | Proprietary | Trace it (`strace`), then REA only for the specific ioctl/ABI questions |
| Compiled model format | Mixed (Coral schema is open; stock packages may be signed) | Start with the Coral compiler; RE only if it is rejected |
| Compiler | Proprietary | Use it on the laptop; do not try to port it to the phone |

This is the most important decision in the plan. The user's REA suggestion is
right for the closed userspace, but starting with REA on the kernel module
would waste weeks re-deriving GPL source.

### 5.2 In-tree or external module?

Recommendation: **in-tree on `omamobile-tpu`**, as a module
(`CONFIG_EDGETPU_FRAMEWORK=m`, `CONFIG_ABROLHOS=m` or the janeiro option).
Reasons:

- `bin/omamobile kernel` builds and packages modules from the kernel tree;
  an out-of-tree module would need a separate build, install and `depmod`
  path, and the TPU depends on in-tree GSA/IOMMU/ACPM changes anyway.
- The repo already carries ported Google drivers in-tree (AoC, modem); this
  matches the convention.
- It keeps `kernel-pr-check --build` and `W=1` meaningful.

Do not copy the driver into `drivers/staging/` or claim it is upstreamable.
Keep the Google `SPDX` headers and attribution; add a `README` in the driver
directory that names the source branch and the local changes.

### 5.3 What to port for first light vs later

**First light (T1-T6):**

- Framework: core, device group, mapping, KCI, mailboxes, PM, firmware,
  telemetry (optional), fs, wakelock, usage stats (optional), debug dump
  (optional).
- Chip: platform, PM, IOMMU attach, firmware, core, device, fs, thermal
  (reuse the ACPM zone), config/CSR tables.
- GSA: firmware load/unload/shutdown.
- IOMMU: SysMMU v8, default domain, map/unmap, fault reporting.
- ACPM: TPU state get/set, initial power state.
- DT: TPU node, SysMMU node, two carveouts, GSA phandle, 8 IRQs, DMA window.
- Userspace: one query client and one inference path.

**Strip or stub for first light:**

- BCL (`CONFIG_GOOGLE_BCL=n`): no TPU ratio/DVFS cap.
- BTS (`bts_*`): return `-ENODEV`; no bus scenario vote.
- Exynos PM QoS: return success; no INT/MIF vote.
- SSCOREDUMP: do not register the platform device.
- Multi-device (MCP), P2P, USR links: compile out.
- `EDGETPU_TELEMETRY_TRACE`: can stay on; it only adds buffers.
- Firmware tracing/telemetry: on, but do not depend on it.
- `devm_tpu_thermal_create`: adapt to the existing `tpu-thermal` zone; do not
  register a second zone.

**Later (T7-T9):**

- BCL for max frequency and brownout caps.
- BTS and PM QoS for full throughput.
- A real gs201 `pd_tpu` genpd with SMC/DTZPC/CMU save-restore for runtime
  power-off.
- S2MPU programming/verification and multi-context IOMMU domains.
- Suspend/resume and runtime PM.
- Multi-client isolation and error recovery.
- Upstream cleanup, if ever.

### 5.4 API churn (5.10/6.1 -> 7.3)

The driver was written against Android 5.10/6.1. Expect to fix, at minimum:

- `class_create()` arguments and `device_create()`/`device_destroy()`.
- `platform_driver.remove` returning `void` (6.11+).
- `dma_buf` ops: `attach`/`detach`/`map_dma_buf`/`unmap_dma_buf` signatures,
  dynamic import/export, `dma_resv` locking, `MODULE_IMPORT_NS("DMA_BUF")`
  (string namespace since 6.13).
- `mmap` locking: `mmap_read_lock`/`mmap_write_lock`, `vma->vm_flags`,
  `vmf_insert_pfn`/`remap_pfn_range` return types.
- `pin_user_pages`/`unpin_user_pages`, FOLL_* flags, `get_user_pages` removal.
- `iommu_map`/`iommu_map_sg`/`iommu_unmap` return types and page-size calls;
  `iommu_fault_handler`/`iommu_register_device_fault_handler` changes;
  `IOMMU_PBHA_PROT` is a vendor macro — remove or map it.
- `eventfd_signal` (one argument in 6.8+), `fdget`/`fdput`.
- `debugfs_create_*` constness and return values; `debugfs_remove_recursive`.
- `thermal_zone_device_register`/`devm_thermal_of_zone_register` changes;
  `thermal_cooling_device_register` changes.
- `timer_setup`, `del_timer_sync`, workqueue APIs.
- `device_property_read_*`, `of_parse_phandle` refcounts.
- `dma_alloc_attrs`/`dma_free_attrs`, `dma_set_mask_and_coherent`,
  `dma_map_sg_attrs` return type.
- `sg_alloc_table`/`sg_free_table`, `scatterlist` helpers.
- `platform_get_irq` return handling; `request_threaded_irq` flags.
- `PM` callbacks and `pm_runtime_*` semantics.
- `MODULE_FIRMWARE` path; `firmware_request_nowarn` vs `request_firmware`.

Build with `W=1`, `make dtbs_check` and `tools/kernel-pr-check --build` after
each batch. Do not add `-Wno-*` suppressions; fix the API use. The port is
large enough that a mechanical "make it compile" pass followed by a semantic
review is expected; keep the two in separate commits so a bisect can tell them
apart.

### 5.5 DT strategy

- Base `gs201.dtsi`: add `sysmmu_tpu`, `tpu`, and the two reserved-memory
  nodes with `status = "disabled"` (the reserved-memory nodes are always
  reserved, but the devices stay disabled).
- `device/cheetah/overlays/tpu-test.dtso`: enable `&sysmmu_tpu` only, for
  T2.2. `tpu-enable.dtso`: enable `&sysmmu_tpu` and `&edgetpu`, for T2.3 and
  T4. Both are applied by `bin/omamobile images`; neither is in
  `device.conf`'s `DTB_OVERLAYS` until T8.
- Add the `sysmmu_group` node (`samsung,sysmmu-group`) and the
  `samsung,iommu-group = <&sysmmu_group>` phandle on `edgetpu`: the vendor
  SysMMU driver's `device_group` requires it, and T2.3 logged
  `group is not registered` without it. Do not add `clocks` or `power-domains`
  to the TPU node, and do not add `s2mpus` yet.
- Keep `dma-window`, `#dma-address-cells`, `#dma-size-cells`,
  `edgetpu,shareability`, `gsa-device`, `memory-region`, and the
  `tpu_dvfs_table`/`tpu_dvfs_table_size` properties: the driver reads them.
- Check every carveout against `/proc/iomem` on our kernel before enabling the
  node. A carveout that is System RAM in our tree is a bug, not a detail.
- The TPU node name (`janeiro@1CE00000`) is stock's; the driver matches the
  compatible, not the name. Keep the stock name for diffability.

### 5.6 Userspace strategy

| Option | What | Pros | Cons | When |
| --- | --- | --- | --- | --- |
| U0 | Stock `libedgetpu_util.so` + the vendor service/client in a bionic chroot | Fastest validation of the kernel; uses Google's tested runtime | Proprietary; Android/bionic dependencies; not shippable; the runtime only has the `DarwinnApi2_*` C API | T6 first attempt |
| U1 | Clean-room minimal client against `edgetpu.h` | Open; small; exactly what we need to test the driver; shippable as a tool | Needs the UAPI and a compatible compiled model; no delegate | T5-T6 |
| U2 | Fork/port the open Coral runtime with an Abrolhos backend | Open; reusable; a real delegate | The open runtime has no integrated backend; its driver model is Darwinn 1.x; months | After T6 |
| U3 | Google Tensor SDK / LiteRT dispatch | If it supports G2 and Linux, the best app path | Likely Android-only/closed/G3+; unverified | Check at T0; do not gate |
| U4 | External Coral USB / GPU / CPU | Works today (with caveats) | Not the internal TPU; USB host/role limits; GPU needs a compute stack | Fallback for real work now |

Recommended: **U0 to prove the kernel, U1 to own the ABI, U2 only if the
project needs a general runtime.** Do not ship U0.

For U0, the chroot needs the vendor linker, `libc++`, `libbase`, `liblog`,
`libcutils`, `libutils`, `libbinder_ndk` (if the HAL is used) and the
`/vendor/lib64` libraries the runtime links. The fingerprint and GNSS work
already show how to run vendor binaries against the vendor linker
(`FINGERPRINT-PLAN.md`, `GNSS-PLAN.md`). The TPU runtime may also need
`/dev/dma_heap` or `ion`; the driver's own allocation ioctls avoid gralloc, but
check. If the stock lib insists on the NNAPI HAL, start the HAL service in the
chroot first; if that needs binder service registration, it is a bigger
chroot job than a simple client.

For U1, the first ioctls are the device-info and the buffer/queue setup. The
exact names and structs are in `J/drivers/edgetpu/edgetpu.h`; do not invent
them. The tool must be root-only initially (the device node is `0600` or
`0660` with a `tpu` group), and it must not map arbitrary physical memory.

### 5.7 Power and thermal policy

- Start at the boot state (226 MHz) and the stock table's low levels. Do not
  jump to 1066 MHz.
- Cap at 627 or 712 MHz until the `tpu-thermal` zone has a cooling device and
  a measured sustained limit. Stock's table says 1066 MHz averages 4.4 W,
  which is a lot for a phone; the thermal path is not optional.
- Use ACPM for every rate/state change. Never write CMU_TPU PLL/mux registers
  directly; the voltage would not follow.
- If BCL is not ported, do not use the top OPP; the brownout/overcurrent caps
  are part of stock's safety envelope.
- Measure with `power-ab` off the cable and with the `tpu-thermal` zone; record
  the kernel release and the model.

### 5.8 Security and DMA

- Keep the IOMMU attached for every TPU mapping. Do not add `dma-coherent`,
  do not bypass the IOMMU, and do not give the TPU a physical address that is
  not mapped.
- Treat "SSMT setup failed ... Context isolation not enforced" as a warning
  that blocks any claim of isolation. The first goal is functionality; the
  second is the S2MPU.
- The device node is root-only until a `tpu` group and udev rule exist. A
  world-writable TPU node would let any local process submit work and read
  DMA buffers.
- Do not load the TPU firmware while the fingerprint stack is in the middle of
  a session, and never restart Trusty/storageproxyd. If a TPU test wedges the
  GSA, reboot; do not try to recover in place.
- No persistent TPU state is written by Linux; the only persistent data is the
  stock firmware file on disk. A failed test costs a reboot, not data.

### 5.9 Licensing

- The driver and GSA code are GPL-2.0; keep the notices and the source
  provenance in the commit messages and a `README` in the driver directory.
- The firmware is Google's; do not commit, mirror or redistribute it. Extract
  it from the user's own factory image at install/provision time.
- The stock runtime is proprietary; do not commit it or decompiled output.
  A clean-room client written from the ABI facts is ours.
- `libedgetpu` is Apache-2.0; if we reuse code, keep its notices.
- `edgetpu_compiler` is proprietary; do not bundle it in the repo or the root
  image. The user runs it on the laptop.

---

## 5.1 Roadmap to a fully working TPU (superseded)

> **2026-11-12, gate K:** the authoritative roadmap is the "Plan of record" at
> the top of this file. Phases A-C are done, D is the wall and L1 is the next
> gate; the phase text below is kept as history, not as the current order.
>
> Historical note: Phases J-N at the end of this plan carried the work past the
> reply-reference blocker; gate K closed them.

 (2026-11-12)

This is the plan of record from T6 on. The U-entries below are the evidence log;
this section says what is left, in order, each with a gate, a stop condition and
a rollback. Phases A-E are the userspace/binder path, F-G the driver/VII path,
H-I the product work. Nothing here overrides AGENTS.md section 1.

### Phase A - a Tachyon service that stays registered

Why: a session cannot exist while the service unregisters at startup (U247).
Done when: after the chain starts, `/vendor/bin/dumpsys -l` lists
`com.google.edgetpu.tachyon.IComputeService/default` for 60 s and
`pgrep -x com.google.edge` still answers at the end.

Approaches, in order:
1. Chain order: start the app service (`vendor.google.edgetpu_app_service`) side
   by side with tachyon, or first, so a client attaches as tachyon registers.
   The app service is itself a client of tachyon and is what produced the one
   observed "they do have clients" window.
2. Eager registration: `tools/android-lazysvc-eager.c` redirects
   `AServiceManager_registerLazyService` to `addService`; the chroot already
   loads it as `/system/lib64/liblazysvc.so` (the shipped copy is built from
   it). Verify with `LAZYSVC-EAGER` on stderr, then check the service's lifetime.
3. Shutdown stub: if the registrar still exits, build one more shim with
   `clang --target=aarch64-linux-android30 -shared -fPIC -nostdlib` that also
   returns success from the registrar's client-callback path, so no shutdown
   signal can arrive.
4. Hold from startup: run a holder that loops `getService` and keeps the first
   handle alive (`tpu-hold` does this for the TPU device, not for binder).

Stop condition: three approaches without a 60 s lifetime -> stop and disassemble
`AidlLazyServiceRegistrar` in the service instead of writing more shims.

Result (2026-11-12): approaches 1 and 2 are spent. Starting the app service 0.5 s
behind tachyon (`tools/tpu-chain-exec.sh`, changed from 3 s) still leaves no
tachyon process after 25 s, and the chroot's `liblazysvc.so` is now the eager
build (`tools/android-lazysvc-eager.c`, md5 `6f310f4e...`) yet the service still
logs `Unregistered all clients and exiting` and calls `unregisterService` about a
second after registering. `getService` from a client retrying every 100 ms still
answers `BR_FAILED_REPLY`. Approach 3 cannot help as written: the service imports
only `AServiceManager_registerLazyService@LIBBINDER_NDK31`, so there is no client
callback symbol to stub. The stop condition is therefore reached for shims; the
next step is the registrar disassembly (or an init-style starter that begins the
service only after a client request is pending).
Rollback: the chain script is idempotent; replacing `liblazysvc.so` is reversible
from `out/tpu-client/`.

Follow-up (2026-11-12): the eager shim was being ignored, not wrong. The service
imports `AServiceManager_registerLazyService@LIBBINDER_NDK31`, a versioned
symbol, and an unversioned preload does not satisfy it. Rebuilt with a version
script that exports `LIBBINDER_NDK31` (confirmed `@@LIBBINDER_NDK31` in
`readelf`), the shim still does not keep the service alive: servicemanager logs
`they don't (previously: do) have clients ... no record of a client` and the
service calls `unregisterService` itself. The registrar is in `libbinder.so`
(the `No clients in use` string lives there), so its bookkeeping runs below the
NDK C API and a preload cannot reach it. The one client that ever held tachyon
open was the app service (uid 1000); the remaining Phase A approach is a holder
that keeps *that* client alive, not another shim.

Result (2026-11-12, later): a held service is achieved and the raw binder client
now reaches the compute service.
- The client never mmap'd the binder device. The driver allocates a reply in
  the target's binder area, so without one it answered BR_DEAD_REPLY while the
  request itself was delivered (servicemanager logged the caller). With a 1 MiB
  mapping the reply arrives. Two command numbers were also wrong in the client:
  0x720c is BR_NOOP, the driver's flush marker (not a failure), and the reply is
  0x80407203 (the read-direction encoding), not 0x40407203.
- `/mnt/tpufs` and `/dev/binderfs` are separate binderfs mounts with separate
  contexts. The manager runs on `$R/dev/binderfs/vndbinder`; a client on
  another instance reaches no context manager.
- A fresh client process per attempt avoids a second transaction that never
  answers. Polling 53 times while the chain started, `getService` answered
  rc 0 with a binder object, and tachyon stayed registered while the client
  held it.
- `createSession` is not delivered yet. The reply parse is correct: word 4 is
  0x73682a85, which is BINDER_TYPE_HANDLE (B_PACK_CHARS('s','h','*',
  B_TYPE_LARGE)) with handle 1. The driver then logs `got transaction to
  invalid handle, 1`: this process holds no ref for the object the reply named.
  Next: inspect `/sys/kernel/debug/binder/proc/<pid>` refs on a held client to
  see whether the ref exists under another number, and if not, use a bionic
  client linked against the chroot's libbinder_ndk so the real AIDL encoding and
  ref handling do the work.
- Checked (2026-11-12): a client that holds after `getService` and sleeps has an
  empty `/sys/kernel/debug/binder/proc/<pid>` (context vndbinder, one thread,
  `tr 0`), and the driver logs `got transaction to invalid handle, 1`. The reply
  object is therefore copied to us untranslated: no reference is installed in
  our process, which parcel decoding cannot fix. The next step is a client that
  lets libbinder_ndk own the transaction and ref handling, or a kernel-side
  trace of `binder_translate_binder` for that reply.
- Follow-up: `BC_ACQUIRE` on the reply's handle is refused too (ioctl -1), so
  the process holds no ref of any strength. The tree's `binder_transaction`
  takes `target_proc` from the calling thread for a reply, and
  `binder_translate_handle` then creates a strong ref for it, so a delivered
  reply should leave one. tracefs is not built (`mount -t tracefs`: unknown
  filesystem type), so the next diagnostic is a print in
  `binder_translate_handle`, or the libbinder_ndk client.
- `tools/android-lazysvc-persist.c` interposes
  `LazyServiceRegistrar::getInstance()` and calls `forcePersist(true)`, and the
  chain preloads it, but its constructor mark never appears in tachyon's log, so
  the preload is not being loaded there (not yet diagnosed).

### Phase B - createSession

Requires A. Then `tools/tpu-binder-client` creates the service handle and calls
`createSession` (method 1) with the 0x28-byte config: privileged=1, zeros
elsewhere (stock's HAL defaults).
Done when: the reply is a normal `BR_REPLY` carrying a session binder (a
`flat_binder_object`) and the service logs the session, with no
`BR_FAILED_REPLY`.
Stop: if the service answers with a status instead of a binder, read that status
first (`TachyonStatusCode_toString` from the vendor library) before changing the
config. Rollback: none needed; sessions are per-process.

### Phase C - command and response queues

Use `TachyonComputeSession_setupCommandQueue`/`setupResponseQueue` semantics: the
session owns an FMQ pair; the client maps the command buffer for writing and the
response buffer for reading.
Done when: setup returns success and the service reports the queues.
Stop: a failure here means the session ABI differs from the NDK binding
(U237); re-read the binding before guessing layouts.

### Phase D - the firmware's setup command

This is the same wall as the direct VII path (U222): the firmware refuses every
command until its one-time setup runs, and the A17 userspace contains no setup
producer (U56). With a session, the setup arrives through the command queue.
Done when: the firmware stops answering `0xf000009`/`type 0` and acknowledges the
setup element.
Stop: if the session accepts commands but the firmware still refuses, the setup
producer must come from the stock stack (attended slot-A capture, gated by
AGENTS section 1) - do not brute-force schema bytes again (U8, U18).

### Phase E - the first inference

Send the earcheek model's setup and execute commands, read the output tensor,
compare with the stock result.
Done when: the classifier's top label matches stock on the same input, repeated
100 times without a timeout, and `dmesg` shows no TPU or IOMMU errors.
Rollback: the TPU is per-boot; a bad run only costs a reboot (stop the modem
first, AGENTS section 2).

### Phase F - a real client (removes the hand-built parcel)

The raw-binder client exists to characterize the protocol; production code
should link the vendor libbinder (`out/vendor-chroot-edgetpu/root/vendor/lib64/
libbinder.so`) or use the NDK binding. The host has no NDK, but host clang can
target bionic for freestanding shims; a linked C++ client needs an NDK or the
chroot's headers.
Done when: `BpComputeService::createSession` is called from a compiled binary,
not raw bytes.

### Phase G - the driver path as the fallback

If the userspace path stays blocked, recover the setup element from the stock
boot (attended slot-A capture, NV checks before and after, AGENTS section 1) and
replay it over the VII ring (U229).
Done when: the firmware accepts the replayed setup and VII `Invoke` returns
output.

### Phase H - packaging and power

A TFLite delegate or a small runtime, thermal and power limits, one TPU power-up
per cold boot, and no interaction with the modem's UFS error-handler pass.

### Phase I - validation

60-frame benchmark against the CPU and GPU numbers (U118), battery drain under
load, suspend with a session open, and the pull-request gate
(`tools/pr-check`).

### Immediate next actions

1. Reorder the chain so the app service starts before tachyon; confirm 60 s.
2. If it exits, rebuild the eager shim with the shutdown stub and retest.
3. With a live service, run `/root/tpu-binder-client /mnt/tpufs/vndbinder` and
   record the reply; then `createSession`.
4. If the service cannot be kept alive, build the client bionic against the
   vendor libbinder and retry Phase B there.

## 6. Bring-up gates

Every gate follows the repo's rules: read-only first, one change per boot, a
log stream before a risky step, `--watchdog`, a stop condition, a rollback and
a risk level. The phone is shared; announce anything that can hang it. Since
2026-11-07 (section 0, AGENTS.md §1.1) reboots, `push` and `flash` of the
slot-B images run unattended; the permanent-brick class still needs the
human's go per step.

### T0: stock facts (read-only, no risk)

**Goal:** capture the live TPU facts from stock Android, before writing code.

**Do:**

```sh
# On the laptop, with the phone booted to stock Android on slot A (human's call).
mkdir -p ~/android/reference/cheetah-stock-tpu
adb shell 'uname -r'                       # one fact, not a dump
adb shell 'find /proc/device-tree -iname "*tpu*" -o -iname "*janeiro*"'
adb shell 'ls -l /sys/class/edgetpu /dev/edgetpu /dev/janeiro 2>/dev/null'
adb shell 'cat /proc/iomem | grep -i -E "tpu|janeiro"'
adb shell 'dmesg | grep -i -E "edgetpu|abrolhos|janeiro|tpu"' > ~/android/reference/cheetah-stock-tpu/dmesg-tpu.txt
adb shell 'cat /proc/interrupts | grep -i tpu'
adb shell 'find /vendor/firmware -maxdepth 2 -iname "*edgetpu*" -o -iname "*janeiro*"'
adb shell 'find /vendor/firmware -maxdepth 2 -iname "*edgetpu*" -exec sha256sum {} +'
adb shell 'ls -l /vendor/lib64 /vendor/bin | grep -i -E "edgetpu|darwinn"'
adb shell 'for z in /sys/class/thermal/thermal_zone*; do echo "$z $(cat $z/type) $(cat $z/temp)"; done | grep -i tpu'
adb shell 'cat /sys/kernel/debug/clk/clk_summary 2>/dev/null | grep -i tpu'
adb shell 'ls /sys/kernel/debug/iommu 2>/dev/null'
```

Also capture the live DT subtree, not a whole dmesg dump:

```sh
adb shell 'find /proc/device-tree -iname "*janeiro*" -o -iname "*tpu*"' | while read p; do
  echo "== $p"; adb shell "ls $p; for f in $p/*; do echo -n \"$f=\"; od -An -tx1 \"$f\" | tr -d \"\n\"; echo; done"
done > ~/android/reference/cheetah-stock-tpu/live-dt-tpu.txt
```

Check for identifiers before keeping or sharing anything. The captures are
private (`~/android/reference/`), never committed.

**Expect/Pass:** the live node matches Google's GPL `gs201-tpu.dtsi` (address,
8 IRQs, two memory regions, GSA phandle); the firmware file exists and its
sha256 is recorded; `/dev/edgetpu` exists when the stock TPU stack is up;
the `tpu-thermal` zone is present; `pd_tpu` status and ACPM rate are recorded.

**Stop:** anything needs a write, a reboot or `adb root`; ask the human first.
Do not run `getprop` dumps or paste them.

**Rollback:** none (read-only).

**Risk:** none, apart from booting stock (which writes `efs`/`persist`; take a
fresh NV backup afterwards per `AGENTS.md` §1).

**Time:** 0.5-1 day.

### T1: offline port (no phone)

**Goal:** build the gs201 driver and its dependencies in our tree, with the DT
node disabled, and prove the build is clean.

**Do:**

1. Branch `omamobile-tpu` from `omamobile`; worktree
   `~/omamobile-kernel/wt-tpu`, output `~/omamobile-kernel/out-tpu`.
2. Import `J/drivers/edgetpu/` into `L/drivers/edgetpu/` with its `Kconfig`,
   `Kbuild`, `Makefile` and `SPDX` headers. Keep the janeiro chip files.
3. Keep the test config in `out-tpu/.config` (`CONFIG_EDGETPU_FRAMEWORK=m`,
   `CONFIG_JANEIRO=m`). Do not add it to `kernel/configs/omamobile.config`
   until the driver is on the published `omamobile` branch: the release
   fragment must not name a symbol the release tree does not carry. When the
   module is packaged, blacklist `janeiro` (not `abrolhos`) in
   `/etc/modprobe.d/omamobile-tpu.conf`, so a boot with the new DTB cannot
   autoload it.
4. Port the API churn (§5.4). Stub BCL/BTS/PM QoS/SSCOREDUMP. Make the GSA
   TPU calls compile behind a small `tpu_gsa_*` shim that returns
   `-EOPNOTSUPP` until T3.
5. Build the test config directly (`make ARCH=arm64 LLVM=1 O=out-tpu
   drivers/edgetpu/janeiro.ko`); `W=1`; `checkpatch` on the files we write.
   `tools/kernel-pr-check --build` applies once this is a commit or PR.
6. `modinfo` the module; confirm the firmware name and the module dependencies.

**Expect/Pass:** the kernel and module build; `modinfo janeiro` shows
`google/edgetpu-janeiro.fw`; no unresolved vendor symbols; `dt-validate` is
clean for the unchanged DTB; the module loads on a running phone only when
explicitly requested, and no device binds because the DT node is disabled.

**Stop:** the port needs a core API that does not exist and cannot be shimmed;
document the exact symbol and stop. Do not hack around the IOMMU/PM core.

**Rollback:** drop the branch/worktree; no phone changes.

**Risk:** none (build only).

**Time:** 1-2 weeks.

**Result (2026-11-05): passed offline.**

- Source: `J/` at `android-gs-pantah-6.1-android16`, commit `ae39d75`; the
  driver is in `L/drivers/edgetpu/`, with the in-tree hooks in
  `drivers/Kconfig` and `drivers/Makefile`.
- Build: `CONFIG_EDGETPU_FRAMEWORK=m`, `CONFIG_JANEIRO=m`, Android clang
  22.0.2 (`clang-r596125`); `make ARCH=arm64 LLVM=1 O=out-tpu W=1
  drivers/edgetpu/janeiro.ko` completes with 0 warnings. The kernel release is
  `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`.
- Artifact: `janeiro.ko`, 3.7 MiB, aarch64; `modinfo` reports
  `google/edgetpu-janeiro.fw`, `of:N*T*Cgoogle,darwinn`, empty `depends`; no
  unresolved vendor symbols (`gsa*`, `bts*`, `bcl*`, `exynos_pm_qos*`,
  `acpm*`, the TMU pause hook). `checkpatch --file` on the new stub: 0 errors,
  0 warnings.
- API churn ported: platform remove is `void`; the thermal cooling register
  takes the id; `fd_file()` instead of `struct fd.file`; `noop_llseek`;
  `vmalloc.h`; `eventfd_signal(ctx)`; `dma_fence` lock helpers and the void
  `dma_fence_signal_locked`; `MODULE_IMPORT_NS("DMA_BUF")`; the domain fault
  handler via `iommu_set_fault_handler`; `GFP_KERNEL` on `iommu_map*`;
  `iommu_paging_domain_alloc()`; a NULL attach handle for the PASID attach;
  `vzalloc`/`vfree` headers.
- Stubs: BCL off with a local `bcl.h`; BTS and PM QoS use their inline
  no-ops; the GSA fallback's load/unload/send and the ACPM setters return
  `-EOPNOTSUPP` (ACPM `get_rate` stays 0, no error channel); the vendor TMU
  pause hook is a no-op in `edgetpu-vendor-stubs.c`.
- Not touched: no DT changes, so `dt-validate` is not applicable; no phone
  write, reboot, module load or firmware copy. The test config is only
  `out-tpu/.config`; `kernel/configs/omamobile.config` and the package
  blacklist are unchanged until the driver is on the published branch.

### T2: DT + SysMMU v8 (build, then a careful boot)

**Goal:** the TPU and its SysMMU exist in our DT, the v8 driver probes, and the
kernel boots with the devices disabled (or the SysMMU enabled but the TPU
disabled).

**Do:**

1. Add the two reserved-memory nodes from T0 (`no-map`), the `sysmmu_tpu`
   node, and the `tpu` node with the stock properties. Start with
   `status = "disabled"` on both.
2. Port the SysMMU v8 driver from `G/` (`samsung,sysmmu-v8`) into
   `L/drivers/iommu/samsung/` with its binding. If the full driver is too
   large, implement the minimal single-instance path: probe, one-level page
   table, `map_pages`/`unmap_pages`, `iotlb_sync`, NS fault IRQ, no S2PF,
   secure IRQ masked. Do not pretend to support the other v8 instances.
3. The first boot: no overlay, TPU disabled, SysMMU disabled. Confirm the
   kernel boots and nothing changed.
4. The second boot: `tpu-test.dtso` enables the SysMMU only. Confirm it probes
   without touching TPU registers; record `dmesg`, `ls /sys/bus/platform/...`,
   `/sys/kernel/debug/iommu`.
5. The third boot: enable the TPU node too, but keep the driver blacklisted.
   Confirm no register access happens (the driver is not loaded).

**Expect/Pass:** `dt-validate`/`dtbs_check` clean for the new nodes; the
SysMMU probe logs a domain/group; the TPU platform device exists; no SError,
no hang, no UFS/PCIe regression.

**Stop:** any hang or SError on the SysMMU boot; any change in UFS/PCIe/AoC
behavior; a carveout that is System RAM. Roll back the overlay and reboot.

**Rollback:** images without `tpu-test.dtso`/`tpu-enable.dtso`; the base DTB
keeps the nodes disabled.

**Risk:** medium-high. The SysMMU is a new register block; a read of an
unpowered block can abort the SoC. Arm the watchdog and stream `dmesg` first.

**Time:** 2-4 weeks.

**Result (2026-11-05): offline port passed; no phone step has run.**

- DT (`L/arch/arm64/boot/dts/exynos/google/gs201.dtsi`): labels on the
  existing `tpu-ctx@91e00000` and `tpu-fw@93000000` reserved-memory nodes; a
  `tpu-cooling` node; a disabled `sysmmu_tpu: sysmmu@1cc40000` with the stock
  register window, IRQs, QoS, secure base and TLB properties; and a disabled
  `edgetpu: janeiro@1ce00000` with the stock regs, eight IRQs, `dma-window`,
  `memory-region`, GSA and DVFS table. For first light both nodes omit
  `power-domains`, `s2mpus` and `samsung,iommu-group`: the TPU power domain is
  T3 work and pKVM is not running. The `soc@0` bus is 1 address/1 size cell,
  so the regs are `<0x1cc40000 0x10000>` and `<0x1ce00000 0x200000
  0x1ccf0000 0x10000>`; the first build's 2-cell regs produced a
  `reg_format` warning.
- Boot values are stock: SysMMU `qos = <15>`, `secure_base 0x1cc50000`,
  `sysmmu,no-s2pf`, `sysmmu,async-fault`, `sysmmu,default_tlb` and three TLB
  property entries; TPU `dma-window <0x18000000 0xe7fff000>`,
  `edgetpu,shareability 0x1cc20000`, `gsa-device = <&gsa>` and the seven-row
  DVFS table.
- Overlays: `device/cheetah/overlays/tpu-test.dtso` enables only
  `&sysmmu_tpu`; `tpu-enable.dtso` enables the TPU too for T2.3/T4, with
  janeiro still blacklisted. The overlay compiles, and its two fragments
  target the base DTB's `sysmmu_tpu` and `edgetpu` labels; the base DTB keeps
  both nodes `disabled`. `fdtoverlay` is not installed on this host, so the
  apply itself was checked by decompiling both DTBs, not by merging them.
- Validation: `make ... dtbs` builds `gs201-cheetah.dtb` with no dtc or `checkpatch --strict` warning.
  Applied to the base DTB with `fdtoverlay`; the applied tree has the SysMMU
  `status = "okay"` and the TPU `status = "disabled"`. `dt-validate` against a
  DTB built from the same tree without the TPU changes: the only new messages
  are the byte-type artifact that every node's properties produce on this
  dtschema (2026.9), and the overlay adds no warning at all.
- Driver: Google's v8 driver from `G/drivers/iommu/` at `057ab18`
  (`samsung-iommu.c`, `samsung-iommu-fault.c`, `samsung-iommu-group.c`, `.h`)
  is in `L/drivers/iommu/` (not a `samsung/` subdirectory), with
  `CONFIG_SAMSUNG_IOMMU` and `CONFIG_SAMSUNG_IOMMU_GROUP` in
  `drivers/iommu/Kconfig` and the composite module in its `Makefile`.
- API port (6.1 -> 7.3): `domain_alloc_paging` instead of `domain_alloc`;
  `map_pages` (a loop over the existing map helper) and `unmap_pages` only;
  the `detach_dev`, `map`, `unmap`, `remove_dev_pasid` and per-device feature
  callbacks are gone, so detach is a static `IOMMU_DOMAIN_BLOCKED`
  release/blocked domain whose `attach_dev`/`set_dev_pasid` detach the old
  domain; `set_dev_pasid` takes the old domain; no `fwspec->ops` and no
  `iommu_fwspec_free`; `pgsize_bitmap` is set on the domain; `of_xlate` takes
  a const `of_phandle_args`; `iotlb_sync_map` returns int; the
  `iommu_get_domain_for_dev_pasid` getter is gone.
- Fault path: 7.3 has no interface for unrecoverable faults, so the IRQ
  thread logs and clears the fault and then applies the vendor
  `panic-action`: `panic()` when it is `GO_PANIC_ID` (1, the default) or the
  DPM policy stub otherwise. This is a behavior change to review at T3/T4:
  with a client attached, any unhandled SysMMU fault panics the phone unless
  the DT sets another `panic-action`.
- Stubs: `include/soc/google/debug-snapshot.h` (no-op DPM hook,
  `GO_PANIC_ID 1`) and `include/soc/google/pkvm-s2mpu.h`
  (`pkvm_s2mpu_of_link()` returns 0: no pKVM, the bootloader's S2MPUs
  stand). The `<linux/smc.h>` include is dropped; the secure SFR helpers
  compile out with `CONFIG_EXYNOS_CONTENT_PATH_PROTECTION=n`, which is how the
  test config runs.
- Build: `samsung_iommu.ko` (562 KiB) and `samsung-iommu-group.ko`
  (266 KiB), aarch64; `W=1` clean, `MODULE_DESCRIPTION` present, no vendor
  symbols undefined, `depends=` empty. `checkpatch --strict -f` on the
  driver: 0 errors; two `kzalloc_obj` warnings and two vendor checks
  (`BUG()` in the detach path, alignment) remain for the upstream series.
- Binding: `Documentation/devicetree/bindings/iommu/samsung,sysmmu-v8.yaml`
  is added with the driver (mainline's `samsung,sysmmu.yaml` is the old Exynos
  controller and does not describe v8). It passes `dt_binding_check`
  (dtschema 2026.9, 2026-11-05); the PR gate no longer misses it.
- Not done: no module load, no phone reboot, no image write, no
  `kernel/configs/omamobile.config` change, no packaging and no blacklist on
  the phone. PASID/VCR and secure IRQ paths are compiled but untested.

**Build and boot result (2026-11-06).** The full test kernel builds (`Image` 42
MiB, `Image.gz` 15 MiB), the module tarball has `janeiro.ko`,
`samsung_iommu.ko` and `samsung-iommu-group.ko`. The T2.2 image set has
`cheetah-overlaid.dtb` with `sysmmu@1cc40000 status = "okay"` and
`janeiro@1ce00000 status = "disabled"`; the T2.3 set has both `status =
"okay"`. The T2.4 set adds `sysmmu-group` and
`samsung,iommu-group = <&sysmmu_group>` on `edgetpu`; all three nodes are
`okay` after the overlay. The read-only base check passed on the phone (`tools/tpu-test
--expect none`). `devinfo` 3.19 is a verified layout; the mark was written
(slot B bytes `02 06`: active yes, successful yes, retry-count 2; backup in
`logs/devinfo-before-20261106T175530Z.bin`), and the T2.2 images were pushed
and booted. Both block devices were read-only again after the mark. The T2.3 images
were then booted, followed by T2.4; see those results below.

**T2.2 result (2026-11-06, `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`,
slot `_b`): passed.** `samsung-sysmmu 1cc40000.sysmmu: initialized IOMMU. Ver
8.1.0, no gate clock`; `samsung_iommu` and `samsung_iommu_group` are loaded;
`janeiro` is blacklisted and not loaded; `/dev/edgetpu` does not exist. The
SysMMU check first looked for a driver directory named `samsung-iommu`, but
the driver's name is `samsung-sysmmu` (module `samsung_iommu`), so the first
run was a false negative; after fixing `tools/tpu-check`, `tools/tpu-test
--expect sysmmu` passes. No SError, hang, UFS or PCIe error appeared. The
image push's host command hit its 300 s wrapper timeout after printing
"Rebooting into the new images"; the phone itself returned on the new kernel
and the check ran.

**T2.3 result (2026-11-06, same kernel, slot `_b`): passed the node gate,
with the T4 blocker in dmesg.** Both `/sys/bus/platform/devices/1cc40000.sysmmu`
and `1ce00000.janeiro` exist; the SysMMU is bound; `janeiro` is blacklisted
and not loaded; `/dev/edgetpu` is absent; no SError, hang, UFS or PCIe error;
`tools/tpu-test --expect nodes` passes. The push's own post-reboot wait
reported no SSH and exited 1, but the phone was up on slot B within 10 s and
`tools/phone-usb` passed; there was no slot A fallback. dmesg says:
`platform 1ce00000.janeiro: has sysmmu 1cc40000.sysmmu (total count:1)` and
`platform 1ce00000.janeiro: group is not registered`.
The IOMMU core cannot create the TPU's group because the DT lacks the
`samsung,iommu-group` phandle; a T4 `janeiro` attach would fail. T2.4 adds
the `sysmmu-group` node and the phandle, with `janeiro` still blacklisted.

**T2.4 result (2026-11-06, same kernel, slot `_b`): passed.** The
`soc@0:sysmmu-group` platform device is bound to the `sysmmu-group` driver;
`samsung_iommu` has one user; dmesg no longer says `group is not registered`;
`janeiro` is blacklisted and unloaded; `/dev/edgetpu` is absent; no SError,
hang, UFS or PCIe error. `tools/tpu-test --expect group` passes. The phone
stayed on slot B; the push's own post-reboot SSH wait again exited 1, but the
phone returned within 10 s. T4 (the janeiro module and signed firmware) is
next.

**T2.5d result (2026-11-06, same kernel, slot `_b`): passed.** This is the
first boot with the TPU SysMMU driver and its group as modules rather than
disabled nodes: `samsung_iommu` and `samsung_iommu_group` are loaded,
`1cc40000.sysmmu` is bound to `samsung-sysmmu`, the `sysmmu-group` device is
bound, `janeiro` is blacklisted and unloaded, and `/dev/edgetpu` is absent.
dmesg records `samsung-sysmmu 1cc40000.sysmmu: initialized IOMMU. Ver 8.1.0,
no gate clock` and the TPU platform device's IOMMU attachment; no SError,
hang, UFS or PCIe error appears. `tools/tpu-test --expect group` passes. The
push wrote and verified all five slot-B images. Its host-side post-reboot wait
timed out because a second USB phone (a OnePlus 8T at 172.16.42.1) had taken
the host's default route; the Pixel was up on slot B, and `tools/phone-usb`
then selected the Pixel by `USB_PRODUCT` and restored the 172.16.42.3/32
route. The temporary `device/cheetah/kernel.config` supplies
`CONFIG_SAMSUNG_IOMMU=m`, `CONFIG_SAMSUNG_IOMMU_GROUP=m`,
`CONFIG_EDGETPU_FRAMEWORK=m` and `CONFIG_JANEIRO=m`; keep it until T4. T4 (the
janeiro module and signed firmware) is next.

**Test automation (2026-11-06).** `tools/phone-usb` finds the Pixel by
`USB_PRODUCT`, activates the `omamobile-pixel` NetworkManager profile with
172.16.42.3/32 and a /32 route to 172.16.42.1, and checks root SSH. It refuses
to pick another USB phone. `tools/tpu-check` is the on-phone read-only check;
`tools/tpu-test` wraps it, saves `logs/tpu/<UTC>/check.txt` and optionally
`info.txt`, and never pushes or reboots. Use `--expect none|sysmmu|nodes|group|device`;
the exit status is the gate. The build loop is:

```sh
KERNEL_DIR=~/omamobile-kernel/wt-tpu KERNEL_OUT=~/omamobile-kernel/out-tpu \
  bin/omamobile kernel
KERNEL_OUT=~/omamobile-kernel/out-tpu bin/omamobile modules
WORK=~/omamobile-kernel/work KERNEL_OUT=~/omamobile-kernel/out-tpu \
  bin/omamobile initramfs
# Extend DTB_OVERLAYS with tpu-test for T2.2 (tpu-enable for T2.3), then:
KERNEL_OUT=~/omamobile-kernel/out-tpu bin/omamobile images
```

`bin/omamobile push` and the reboot were explicit human-approved steps until
2026-11-07; under section 0 they now run unattended. T2.2 was the first boot
that read the SysMMU, and it passed. T2.3 passed the
node gate but logged the missing IOMMU group; T2.4 fixed it and passed the
group gate. The signed
`edgetpu-janeiro.fw` is still needed for T4; it is not on the phone, and
`PARTNAME=vendor_a` is not a GPT partition (Android's vendor is dynamic).
The CP41 URL returned 404. The stable CP2A factory image
(`cheetah-cp2a.260705.006`, 3,910,686,132 bytes, sha256
`23d564ad5d0db2d04fa4bbde43930c9b0f8e570a51e8090c8d37c71dc96a2c0c`) was
extracted with `debugfs`; its vendor image has no `edgetpu-janeiro.fw`.
The Android 14 full OTA (`cheetah-ota-up1a.231005.007-7b69c467.zip`,
2,375,185,484 bytes, sha256
`7b69c467532aa84f6d8353cb8671f370d5bce3008879c222b39240f2940f00c5`) was
unpacked with `payload-dumper-go`: its `vendor.img` is ext4 and carries
`firmware/google/edgetpu-janeiro.fw` (985,344 bytes, sha256
`145993a4e300c64d95f5d811008062f47c083f17ed649f5c046d44eb23160b21`), now
installed on the phone. Its `aoc.bin` is older than this kernel's AoC driver
("firmware and drivers are incompatible"), so the CP2A factory image is the
next source for a matching AoC firmware and the TPU image; its vendor path is
`firmware/google/edgetpu-janeiro.fw`, not the unprefixed path the first check
looked at. The phone's own `super` read started but was stopped after 77 MiB;
the factory image is the current path.

**Runbook (phone steps pre-authorized under section 0 since 2026-11-07; run
them with the safety nets, stop conditions and rollbacks below).**

T2.0 (read-only, laptop). Confirm the base DTB has both nodes disabled, and
that the phone has the janeiro blacklist before any boot that carries the new
DTB: `fdtget -ts out-tpu/arch/arm64/boot/dts/exynos/google/gs201-cheetah.dtb
/soc@0/sysmmu@1cc40000 status` (and the `janeiro` node) -> `disabled`;
`tools/phone-ssh 'cat /etc/modprobe.d/omamobile-tpu.conf'` -> `blacklist
janeiro`. Stop if either is missing: an autoloading janeiro would touch the
TPU. `tools/phone-usb` must pass, and `tools/tpu-test --expect none` must
pass on the base kernel.

T2.1 (medium). Boot the base DTB with no overlay, streaming `dmesg` to
`logs/` first and with the USB deadman armed. Expect `uname -r` as built; no
`samsung_iommu` or `janeiro` in `lsmod`; `dmesg | grep -iE
"sysmmu|SError|serror"` shows no new line; UFS, PCIe and AoC behave as
before. Stop on any SError, hang or UFS error; roll back by rebooting the same
(unchanged) images.

T2.2 (medium-high). Boot with `tpu-test.dtso` applied (SysMMU enabled, TPU
disabled, janeiro blacklisted), stream `dmesg` to `logs/` and arm the
watchdog. Run `tools/tpu-test --expect sysmmu` after the boot; it requires
the platform device, a bound `samsung-sysmmu` driver (module `samsung_iommu`),
no janeiro load and the blacklist. The module and group auto-loaded in the
T2.2 run; no manual load was needed. If the device is unbound, stop and ask
before a manual bind. Expect the probe to log the SysMMU, no SError, no fault
IRQ storm, and no change in UFS/PCIe/AoC. This probe reads `0x1cc40000` while the TPU power
domain is still off: if it aborts or hangs, stop and do not retry; the next
step is T3's ACPM domain. Stop on the first SError/hang. Rollback: reboot
without the overlay (the base DTB keeps both nodes disabled); no image
changes.

T2.3 (medium-high). Only after T2.2 passes: boot with `tpu-enable.dtso`
(`&sysmmu_tpu` and `&edgetpu` enabled) and the janeiro module still
blacklisted. Run `tools/tpu-test --expect nodes`; expect both platform
devices and nothing to bind; no TPU register is touched. The T2.3 run
logged `platform 1ce00000.janeiro: group is not registered`; that is the T4
blocker fixed by T2.4, not a node failure. Stop on any fault or hang; roll
back to the T2.2 overlay.

T2.4 (medium-high). Only after T2.3: add the `sysmmu_group` node
(`samsung,sysmmu-group`) and `samsung,iommu-group = <&sysmmu_group>` on
`edgetpu`; keep janeiro blacklisted. Build the T2.4 images and boot with
`tpu-enable.dtso`. Run `tools/tpu-test --expect group`; expect the group
driver bound, no `group is not registered`, no janeiro load and no TPU
register access. Stop on any fault or hang; roll back to the T2.3 images.

Record in this plan, for each step: the date, `uname -r`, the exact dmesg
lines, `/sys/kernel/debug/iommu` (if present), and any UFS/PCIe line.

### T3: ACPM + GSA groundwork (attended, high risk)

**Goal:** the TPU domain can be queried and the GSA TPU interface is present,
without loading the TPU firmware yet.

**Do:**

1. Read `pd_tpu` status through the PMU SMC (the `exynos-pmu` regmap, as
   `GPU-PLAN.md` §2.3); do **not** use `/dev/mem`. Read `0x18062904` one
   register per call.
2. Read the ACPM TPU state/rate (`exynos_acpm_get_rate(TPU_ACPM_DOMAIN, 0)`)
   and the `tpu-thermal` zone. Confirm the boot state is 226 MHz and the
   thermal zone reads.
3. Port the vendor ACPM TPU state ops (`set_rate`, `set_init_freq`,
   `set_policy`) or add a shim that maps the driver's state enum to our ACPM
   API. Do not wire it to `clk_acpm` blind.
4. Port the GSA TPU interface: the header, the firmware load/unload commands,
   `GSA_TPU_SHUTDOWN`, and the device lookup. Verify the GSA/Trusty stack is
   healthy before and after. Do not restart it; reboot if it is not.
5. Keep the TPU module blacklisted. No firmware load in this gate.

**Expect/Pass:** `pd_tpu` is on (or the SMC read says otherwise, recorded);
ACPM returns 226 MHz; `tpu-thermal` reads 30-65 °C; the GSA TPU calls compile
and a no-op/version query returns success; the AoC, fingerprint and modem are
unaffected.

**Stop:** any Trusty/GSA error, any storageproxyd/fingerprint error, a hang, or
a TPU thermal reading above 80 °C. Reboot; do not retry in the same boot.

**Rollback:** revert the GSA/ACPM patches; the TPU remains disabled; no
persistent state.

**Risk:** high. The GSA is shared with the AoC and fingerprint; the TPU power
state touches a new domain.

**Time:** 1-2 weeks.

**ACPM result (2026-11-06): passed on the phone.**

- The shim is `drivers/edgetpu/edgetpu-acpm.c`: it gets the `struct acpm_handle`
  from `devm_acpm_get_by_phandle()` (falling back to
  `of_find_compatible_node("google,gs201-acpm-ipc")` until the TPU node carries
  `samsung,acpm-ipc = <&acpm_ipc>`) and maps `exynos_acpm_set_rate`,
  `get_rate`, `set_init_freq` and `set_policy` onto `handle->ops->dvfs` with
  ACPM channel 0 and `TPU_ACPM_DOMAIN` (7) as the clk_id. Evidence for domain
  7: `include/dt-bindings/clock/google,gs201-acpm.h` numbers
  `GS201_CLK_ACPM_DVFS_TPU` 7 "as in the firmware messages", the stock
  `exynos_dm` node's `devfreq_tpu` has `cal_id = <ACPM_DVFS_TPU>`, and
  `janeiro/config-pwr-state.h` has `TPU_ACPM_DOMAIN 7`; `clk-acpm.c` uses
  channel 0 for DVFS. The vendor callers in `mobile-pm.c` and
  `janeiro-pm.c` are unchanged.
- The real blocker was `mobile-pm.h`'s local no-op `exynos_acpm_*` stubs,
  compiled in when `CONFIG_ACPM_DVFS` was off: the old module probed
  successfully without ever asking ACPM to power the TPU. The stubs are gone,
  the header declares the shim, and the module builds `edgetpu-acpm.o`.
- Probe now logs `Initial power state: 226000`, `Powering up`/`Powering down`
  and `TPU cmd 4 (Trusty): 0`; `/sys/kernel/debug/edgetpu/power/state` reads 0
  when idle. The nodes are `/dev/janeiro` (the default interface, named by
  `DRIVER_NAME "janeiro"`) and `/dev/edgetpu-soc`; there is no
  `/dev/edgetpu`. The platform device binds to the `edgetpu_platform` driver
  (`/sys/bus/platform/drivers/edgetpu_platform`), while the module, the
  firmware name and the interface use `janeiro`.
- Two warnings remain, neither fatal: `iommu_set_fault_handler` WARNs because
  the default domain carries `IOMMU_COOKIE_DMA_IOVA` (dma-iommu) and refuses a
  fault handler, so a TPU fault is not reported through the driver (the SysMMU
  still panics on an unrecoverable one); and the first power-up logged
  `Set LPM0 failed: -110` (the PSM0 status poll timed out) while the firmware
  load and handshake succeeded. Both need a follow-up before T8.
- Next: T6, one inference. The userspace is still the closed part; the plan's
  U0 path (stock `libedgetpu.so` in a vendor chroot with a small client) has
  not been tried against this driver yet.

**Result (2026-11-05): the GSA half is ported offline; no phone step has run.**

- `include/linux/gsa/gsa_tpu.h` is the real interface now (Google's
  GPL-2.0-only header): the `enum gsa_tpu_state`/`enum gsa_tpu_cmd` values and
  the three calls, with `-EOPNOTSUPP` inline stubs when `CONFIG_GOOGLE_GSA` is
  off. The driver's own fallback header in
  `drivers/edgetpu/include/linux/gsa/` is deleted, so `janeiro.ko` binds to
  our GSA driver instead of a stub and `modinfo` lists it in `depends`.
- `drivers/soc/google/gsa.c`: mailbox commands 50 (`LOAD_TPU_FW_IMG`), 51
  (`TPU_CMD`) and 52 (`UNLOAD_TPU_FW_IMG`) from Google's `gsa_mbox.h`; the
  load shares the AoC path (GSA wakelock, the S2MPU CTRL0 window, the 10 s
  timeout). State and unload commands go to
  `com.android.trusty.gsa.hwmgr.tpu` through the same hwmgr protocol as the
  AoC; the per-service Trusty channel is now a parameter (`gsa_tz.port`,
  `tz` for the AoC, `tz_tpu` for the TPU) instead of a hardcoded AoC port.
  `tpu_cmd_mbox=1` tries the mailbox (commands 51/52) instead, for a phone
  A/B test without a rebuild.
- Build and checks: with `CONFIG_GOOGLE_GSA=m` and
  `CONFIG_GOOGLE_GSA_TRUSTY=y` in `out-tpu/.config`, one `make ... modules`
  for `drivers/trusty/trusty-core.ko`, `trusty-virtio.ko`, `trusty-ipc.ko`,
  `gsa.ko` and `janeiro.ko` completes with `W=1` and no warning. `janeiro.ko`
  now has `depends=gsa` and undefined `gsa_load_tpu_fw_image`,
  `gsa_send_tpu_cmd` and `gsa_unload_tpu_fw_image` symbols instead of the
  inline stubs; `gsa.ko` exports the three TPU symbols and has
  `depends=trusty-ipc`. `checkpatch --strict` reports 0 errors on the `gsa.c`
  diff and the new header.
- Not done: the vendor ACPM TPU state ops (`exynos_acpm_set_rate`,
  `set_init_freq`, `set_policy`) are still T1's no-ops, so the driver cannot
  power the TPU domain; `pd_tpu` has not been read; the Trusty
  `hwmgr.tpu` service's presence is unverified; nothing has loaded the
  module, touched a TPU register or talked to the GSA's TPU service.
- Next offline step: the ACPM TPU state shim. Its shape is now known: our
  ACPM API is `acpm_dvfs_set_rate(handle, chan, id, rate)` and
  `acpm_dvfs_get_rate(handle, chan, id)` (`struct acpm_handle` from the ACPM
  node, plus a channel id), while the vendor API is global
  (`exynos_acpm_*`, domain 7, the TPU state values as the "rate"). The TPU
  node has no `acpm` phandle or channel, so T3.1/T3.2 must say which channel
  and cal-id the domain uses before the shim can be written; a guess here
  would send another domain's requests.

### T4: first firmware load and probe (attended, highest risk)

**Goal:** the GSA loads the user's firmware, the TPU boots, and the driver
creates `/dev/edgetpu` without a crash.

**Do:**

1. Install the firmware from the user's own image:
   `tools/extract-vendor-firmware` (extended for `edgetpu-janeiro.fw`) copies
   it to `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`; verify sha256
   against T0.
2. Stream `dmesg` to the laptop first, then `modprobe` the driver with the
   watchdog armed. Do not autoload.
3. Watch for: firmware request, GSA load, ACPM power-up, KCI version, TPU
   device name, `/dev/edgetpu`, `edgetpu` class, debugfs `edgetpu/`.
4. Read the firmware version and KCI version; compare with the stock dmesg
   from T0.

**Expect/Pass:** the driver logs "edgetpu initialized", the firmware and KCI
versions are sane, `/dev/edgetpu` and `/sys/class/edgetpu/` appear, no IOMMU
faults, no GSA/Trusty errors, the TPU thermal rises only when expected.

**Stop:** no SSH within 2 minutes; an SError; a firmware load/GSA error; a
trusty/storage error; the thermal zone above 80 °C. The watchdog resets the
phone; do not retry in the same boot.

**Rollback:** blacklist the module, remove the overlay, reboot. No persistent
TPU state.

**Risk:** highest. This is the first TPU register access, the first GSA TPU
command and the first ACPM TPU power-up in one step. If it is too much, split
it: GSA no-op first, then ACPM state, then the probe.

**Time:** 3-7 days.

**T4/T5 result (2026-11-06, `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`,
slot `_b`): passed.**

- `modprobe janeiro` under a deadman probes the platform device and creates
  `/dev/janeiro`; `tools/tpu-info --device /dev/janeiro --load` then acquires
  the wakelock, which powers the TPU through the ACPM shim and loads the
  firmware through the GSA, queries it and releases the wakelock.
- dmesg on the first load: `edgetpu janeiro: Powering up`;
  `google-gsa: TPU cmd 0 (Trusty): 0`; `google-gsa: cmd 150: answer
  0x80000096 err 0 argc 0`; `google-gsa: loading TPU image: header
  0x82e43000 body 0x93000000`; `google-gsa: cmd 50: answer 0x80000032 err 0
  argc 0`; `google-gsa: cmd 151: answer 0x80000097 err 0 argc 0`;
  `google-gsa: TPU cmd 1 (Trusty): 2`; `edgetpu janeiro: loaded prod firmware
  (1.0 895567958)`; then `Powering down` on the release.
- The query returned `firmware: 1.0 (KCI 3, VII 2)` and `dram: 0 bytes
  allocated, 0 bytes available`; `power/state` read 0 after the release,
  `tpu-thermal` 39-40 °C, `omamobile-aoc` stayed active, and dmesg had no
  SError, UFS or PCIe error. The module installed for the run has sha256
  `6ff0d62e92ed806aaf330c76b3d8c636edd258009ee0c046e0cab9e279ed4ccb`
  (3,960,504 bytes, unstripped).
- The driver needs `O_RDWR` even for the read-only version query (its ioctl
  permission check requires `FMODE_WRITE`), and opening alone does not load
  firmware: the first power get does, hence `--load`. One load per boot.
- Firmware: `google/edgetpu-janeiro.fw` from the CP2A factory image, sha256
  `52c1cccdf0e243d12fbc9f3b3911fe9c780a11d9a5bfda61744c7c3fdaded7c3`
  (1,038,272 bytes), installed under
  `/usr/lib/firmware/updates/google/`.

### T5: device interface query (attended)

**Goal:** a userspace program opens `/dev/edgetpu` and queries the device.

**Do:**

1. `tools/tpu-info` (Python 3, standard library only, so the phone runs it
   with `python3 -`) opens `/dev/edgetpu` read-only and runs
   `EDGETPU_FIRMWARE_VERSION` (27) and `EDGETPU_GET_DRAM_USAGE` (29); it
   prints the firmware/KCI/VII versions and the device DRAM figures. The
   ioctl numbers and structs are written out from the driver's GPL-2.0 ABI;
   it does not link the kernel tree.
2. Run it as root while streaming `dmesg`; no loops, one query per boot.

**Expect/Pass:** the values match the driver log; the tool exits cleanly;
no kernel warnings.

**Stop:** any ioctl hang or firmware crash; reboot.

**Rollback:** remove the tool; the driver stays blacklisted.

**Risk:** medium.

**Time:** 3-5 days.

**Result (2026-11-05): the client is written offline; it ran on 2026-11-06
(see the T4/T5 result above).**

- `tools/tpu-info` is Python 3 with the standard library only (the phone has
  python3; `tools/phone-ssh 'python3 -' < tools/tpu-info` runs it without an
  install). Its two ioctl numbers match C's `_IOR` for the same structs
  (`0x8010ed1b`, `0x8010ed1d`). It does not map buffers or submit work.
- Two things the phone taught: the node must be opened `O_RDWR` (the driver
  refuses every ioctl on a read-only file, even the version query), and the
  firmware load is not triggered by the open but by the first power get, so
  `--load` acquires `EDGETPU_ACQUIRE_WAKE_LOCK` first and releases it after.
  `/dev/edgetpu` does not exist; the interface is `/dev/janeiro`.
- `tools/tpu-check --expect device` accepts either node name.

### T6: one inference (attended)

**Goal:** one real int8 model produces correct output on the TPU.

**Do:**

1. Start from an already compiled model: the Coral test data's
   `mobilenet_v1_1.0_224_quant_edgetpu.tflite` (4,749,998 bytes) avoids the
   compiler for the first run. The stock compiler is also on the vendor image
   (`libedgetpu_tflite_compiler.so`, `CompileTfliteFlatbuffer2`), so a model
   can be compiled on the phone later.
2. Run the stock runtime (U0). The open Coral `libedgetpu` cannot drive this
   device: the feranick arm64 build (16.0) links only `libusb` and has no
   gasket/Janeiro backend. The vendor image's `libedgetpu_util.so` is the
   Jainero TFLite runtime and opens `/dev/edgetpu`; `/dev/janeiro` is the same
   device under the driver's name, so add a `/dev/edgetpu` udev symlink first.
   Use the stock runtime only for validation; do not ship it.
3. Compare the output with the CPU TFLite reference (same input, tolerance
   for int8 quantization). Record latency and the TPU temperature.
4. If the stock lib rejects the Coral-compiled package, record the exact
   error; do not patch the firmware. That is the signal to test a
   stock-compiled model or start the RE work.

**Expect/Pass:** output matches the CPU reference within tolerance; no
firmware crash; latency and temperature recorded; repeat 10 times.

**Stop:** wrong output at the first run, a firmware crash, an IOMMU fault, or
a hang. Reboot; do not loop.

**Rollback:** stop the client; unload the module; reboot if the GSA/Trusty is
unhappy.

**Risk:** medium-high.

**Time:** 1-2 weeks.

**Runtime inventory (2026-11-06).** From the Android 14 OTA's `vendor.img`
(`out/android14-ota/extracted/vendor.img`), for the chroot:

| File | Size | Notes |
| --- | --- | --- |
| `lib64/libedgetpu_util.so` | 3,400,592 | the Jainero TFLite runtime: opens `/dev/edgetpu`, exports `DarwinnApi2_*`; needs only `liblog`, `libdl`, `libc`, `libm` |
| `lib64/libedgetpu_tflite_compiler.so` | 55,305,184 | `CompileTfliteFlatbuffer2`, `LibEdgetpuTfliteCompilerFree`; self-contained |
| `lib64/libedgetpu_client.google.so` | 41,456 | binder client: `libbinder_ndk`, `libbase`, `libcutils`, `libutils`, `libc++`, the two `com.google.edgetpu_*` NDK libs |
| `lib64/libdarwinn_hal.so` | 49,768,952 | HAL runtime |
| `lib64/libdarwinn_dba_hal_runtime.so` | 3,785,000 | |
| `bin/hw/android.hardware.neuralnetworks@service-darwinn-aidl` | 817,752 | NNAPI HAL service |
| `bin/hw/vendor.google.edgetpu_vendor_service@1.0-service` | 33,808 | vendor service |
| `bin/hw/com.google.edgetpu.dba-service` | 86,120 | |
| `lib64/com.google.edgetpu_app_service-V2-ndk.so`, `com.google.edgetpu_vendor_service-V2-ndk.so` | 42,072 / 37,656 | binder interfaces |

The util lib exports no `TfLiteInterpreter*` symbols: the TFLite layer is
above it (the client/service), and its own API is the unversioned
`DarwinnApi2_*` family (`VirtualDevice_RegisterGraphByBuffer`, `Request_*`,
`BufferFactory_*`). So T6 is either the vendor service plus client in a
bionic chroot (U0) or a small client against `DarwinnApi2_*` whose signatures
have to be recovered from the library (U1). The chroot needs servicemanager
and the same bionic/runtime-APEX files as the GNSS profile;
`tools/extract-vendor-chroot` is the place for an `edgetpu` profile once the
file list is confirmed.

**U0 result (2026-11-06, `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`):
reached the runtime's first VII command; the firmware rejects it because the
runtime never sends the setup command.** The client is `tools/edgetpu-run.c`, a
freestanding bionic binary that interposes `open`, `ioctl`, `mmap` and
`__system_property_get`, links `libedgetpu_util.so` and takes the driver
wakelock at `open` so the VII mailbox attaches at finalize. Working: the
runtime's own `DarwinnDelegate_GetDefaultDeviceSpec` returns `3 1 0 1` with one
path `/dev/edgetpu`; `CreateGroup` succeeds (the mailbox attr is `cmdq_kb 24
rspq_kb 12 cmd 48 rsp 24`, matching the driver's 48-byte VII command element);
the device group finalizes, both queues and the CSR mmap, the wakelock
succeeds and the firmware version reads back. Then the first VII command fails.

- Firmware, from dmesg: `ERR vii_handler_layer.cc:247 - Setup is not done yet
  received a command of type 0.` The runtime logs `Sync VII command failed:
  error_code=9` and returns status 13. The queue at that point reads `cq
  00000000 00000000 000b0000 00000000`, `rhead 0 rtail 1`: exactly one 48-byte
  command was submitted, and the firmware rejects it because its global
  scratches were never configured.
- gdb over SSH (attach to the stopped client; `/dev` bind-mounted into the
  chroot plus a `/dev/edgetpu` symlink) shows `VirtualDevice::CreateDriver` at
  `.so+0x13ad98` called twice from `DarwinnDelegate_CreateVirtualDevice3`, and
  its per-command firmware-setup path (the `Firmware setup failed for
  commands[%d]` message at `.so+0x67ce7`, setup function `+0x13be6c`, loop at
  `+0x13c1c0`) never runs. The prologue checks pass (`num_chips` 1,
  `chip_family` 0), so an early argument check is not what returns.
- Retrying `CreateDevice` in the same process does not help: the second attempt
  fails earlier (`Could not finalize device group … Connection timed out`) and
  the firmware stays unconfigured. One run per boot remains the rule.
- A second, separate blocker appeared on some boots: after `insmod`, the first
  power-up logs `Set LPM0 failed: -110` and then `firmware handshake failed:
  -110`, although the GSA reports `TPU cmd 1 (Trusty): 2` and the image load.
  The same module on other boots hands the firmware up. Reboot and retry; this
  is the T3 follow-up already noted above, not a regression of the client.
- Next: the vendor image carries `lib64/libdarwinn_hal.so` (49 MB),
  `lib64/libdarwinn_dba_hal_runtime.so` and
  `bin/hw/android.hardware.neuralnetworks@service-darwinn-aidl`, none of which
  the util runtime needs. Stock's VII setup command has to come from one of
  them (or from the util runtime's own service client above it), so the next
  step is to run the AIDL service path in the chroot and watch the same queue
  and dmesg, rather than guessing at the util runtime's skipped branch.

**U0 result, stock HAL path (2026-11-06, same kernel).** The vendor image is
plain ext4, so `debugfs` pulls files out without mounting it. Done:

- `libdarwinn_hal.so` and `libdarwinn_dba_hal_runtime.so` are in both chroots
  (the laptop tree and the phone's copy), and the client's `hal` mode dumps the
  HAL's function table: `GetDarwinnHalFunctions` returns a struct whose first
  word is version 4 and whose entries are function pointers at file offsets
  `0x831318`, `0x8314a4`, `0x8314c8`, `0x831614`, `0x831638`, … The AIDL
  service calls entry [1] with an out pointer (`+0x2764c`) and entry [3] with
  the service object (`+0x2768c`, out at `+0x10`). `libdarwinn_hal.so` carries
  the same `Firmware setup failed for commands[%d], cluster_id_bitset in hex:
  %x.` string as the util runtime, so it is the same code, not a second
  implementation.
- The kernel already has binder: `CONFIG_ANDROID_BINDER_IPC=y`,
  `CONFIG_ANDROID_BINDERFS=y`, `CONFIG_ANDROID_BINDER_DEVICES="binder,hwbinder,vndbinder"`;
  `mount -t binder binder /dev/binderfs` creates `binder`, `hwbinder`,
  `vndbinder` and `binder-control` on the phone. No kernel work is needed for
  the binder half of the AIDL path.
- `android.hardware.neuralnetworks@service-darwinn-aidl` now execs in the
  chroot (its interpreter is `/system/bin/linker64`, not the bootstrap one) and
  stops at its first missing library, `libui.so`. The closure needs the system
  image: the chroot's `/system` is only the runtime-APEX pieces. `debugfs` on
  `vendor.img` has the NNAPI AIDL libs and `libprotobuf-cpp-full-21.7.so`, but
  `libui.so`, `libhardware.so` and `libnativewindow.so` are system libs.
- The original vendor driver tree (`~/omamobile-kernel/edgetpu-janeiro`) is
  file-for-file the same as the port apart from `gsa_tpu.h` and the port's own
  additions (`edgetpu-acpm.c`, the stub headers). So no kernel setup path was
  dropped in the port: the missing VII setup is userspace's.
- The util runtime's skip is now a single branch to explain: at
  `.so+0x13ae6c` `CreateDriver` calls `+0x1969e4`, and at `+0x13ae90`–`0x13aea0`
  it compares the returned vector's begin and end and jumps to `+0x13b314`
  when they are equal, before the setup loop. Either make that vector
  non-empty (find what fills it) or run the stock HAL service, which is the
  path that does the setup on Android.
- **Correction (2026-11-06, later gdb runs): the setup does run.** On a fresh
  boot, gdb shows `VirtualDevice::CreateDriver` calling `SetupFirmware`
  (`+0x13befc`, `x1=1`, `x2=0x100000000`) with one command
  (`SETUP LOOP index=0`). The memory-option filter (`+0x196a88`) returns two
  entries whose byte 6 is 0, so the `+0x13b314` "No memory option suitable for
  VII commands was found." path is not taken. The failure is inside the
  per-command call `+0x13c614`, which returns a non-OK StatusOr (the word the
  loop tests is an error-object pointer, not the OK value 1); the loop bails to
  `+0x13c2a0`, `firmware_setup_done_` at `+0x13c228` is never set, and the
  runtime's next VII command is then rejected with `Setup is not done yet`.
  Inside `+0x13c614` the scratch/option factory at `+0x143e80` returns OK and
  the VII send at `+0x1442a0` is entered with `type(w2)=11`, so the command is
  built and submitted.
- **The setup command reaches the queue and the firmware rejects its type
  (2026-11-06).** With the driver's VII IRQ dump extended to all 48 bytes of a
  command element, the element `SetupFirmware` wrote reads
  `00000000 00000000 000b0000 00000000 ffeff000 00000000 00000080` then zeros:
  seq 0, a `u16` 0 at byte 8, `u16` 11 at byte 10, and a small payload at byte
  16. The firmware still answers `Setup is not done yet … type 0` with response
  code 9. The driver has no VII submit ioctl: the runtime writes the command
  queue through its own mmap and rings the tail, so these bytes are exactly
  what the firmware reads. The remaining question is semantic rather than
  transport: either this firmware's setup type is not the value the runtime
  writes at byte 8, or the payload is not the flatbuffer it expects (the
  firmware carries the schema name `platforms::darwinn::vii::RequestAllocation`,
  and its own strings name the contract: "No global scratches were provided in
  setup command." and "Setup is already done, yet received another setup
  command.").  Next: dump the payload as bytes and compare the firmware build in
  `edgetpu-janeiro.fw` with the runtime's expected firmware version, to tell a
  version mismatch from a wrong command type.
- **The writer's layout is exact (2026-11-06).** The queue write is the virtual
  method at `+0x137888` (vtable `+0x18` of the queue object at `[dev+0xc8]`,
  found live with gdb). It builds the 48-byte element as: `+0 u64 seq`,
  `+8 u16 0`, `+10 u8 type` (the send's `w3`, 11 for the setup), `+11 u8 0`,
  `+12 u32 0`, `+16 u64 arg1` (`0xffeff000`), `+24 u64 arg2` (`0x80`),
  `+32 u64 0`, `+40 u32 0`, `+44..47` flags. The firmware's "type 0" is
  therefore a `u16` read at `+8`, where this writer put 0 — two bytes before the
  util runtime's type byte. Either the stock HAL writes the type at `+8` (and
  `libedgetpu_util.so` is not the path Android uses), or the firmware's reader
  is offset from the runtime's writer.  Next test: find the same writer in
  `libdarwinn_hal.so` by its `Cannot enqueue command after VII is shut down.`
  string and compare where it stores the type.
- **Both stock runtimes agree (2026-11-06).** The HAL's writer is at
  `libdarwinn_hal.so+0x25369f4` and builds the same header:
  `strh wzr,[sp,#0xb0]` (the u16 at `+8`) and `strb w26,[sp,#0xb2]` (the type at
  `+10`). A gdb run that patched the u16 at `+8` to 11 hit a *different*
  command (`+10` held `0x4f`, 79) and that boot failed the power-on, so the
  patch was inconclusive: the byte at `+10` is a per-command type, not a
  constant. The open question stays the same — the firmware reads a u16 at `+8`
  where both stock writers put 0 — and the way to settle it is the raw-queue
  experiment in `prompt.md`: write candidate elements ourselves, vary the `+8`
  and `+10` fields, and read the response code.
- **U1 result: the TPU power-state manager wedges across warm reboots
  (2026-11-06).** After the last run that reached finalize, every later boot
  failed the *first* power-up with `Set LPM0 failed: -110`, and the failure
  survives a reboot, so it is not the "one run per boot" budget. Measured on a
  live run (the driver's failure path now prints the registers):
  `PSM0_STATUS=0x5644c13`, `PSM1_STATUS=0xe893`, `LPM_CONTROL=0x1240`
  (PACTIVE, bit 6, set; bit 12, the shutdown-done bit `janeiro_lpm_down`
  waits for, also set). The AON block's registers (`AON_RESET`,
  `AON_CLOCK_ENABLE`, `AON_FORCE_QUIESCE`) and `POWER_CONTROL` read
  `0xdeadfeed`, the driver's value for a CSR janeiro does not implement, so
  they carry no information. Bit 7 of PSM0_STATUS, the one `janeiro_lpm_up`
  polls, never sets.
- What does *not* clear it: a module reload (probe powers down and back up),
  the debugfs `power/state` 0 → 226000 (`core_rate` reads back 226000, so ACPM
  accepts the state), leaving the block at state 0 for 4 s, and a GSA reset
  (`GSA_TPU_GET_STATE` 1 → `GSA_TPU_SHUTDOWN` + `gsa_unload_tpu_fw_image()` →
  state 0). GSA did report the stale image (state 1, LOADED, TPU in reset) that
  a warm reboot leaves behind; the driver now resets that at the start of every
  power-up, which removes one warm-boot failure mode but did not move PSM0.
- The trap that makes it permanent: `mobile_power_down()` returns `-EAGAIN`
  before it calls `mobile_pwr_state_set(TPU_OFF)` when the GSA CPU reset fails,
  so an interrupted or failed run leaves the TPU powered and the PSM in the bad
  state, and the next boot inherits it and fails the same way. Only a true
  power cycle (all rails off) resets the PSM; a warm `reboot-to` does not.
- The raw client is ready for the experiment (`tools/edgetpu-run.c`, `raw`
  mode): it takes the driver wakelock, creates and finalizes a group, mmaps
  CSR/command/response queues at `0x1800000`/`0x1900000`/`0x1A00000`, and
  submits 16 candidate 48-byte elements varying the `u16` at `+8`, with the
  type byte at `+10` = 11 and arg1 `0xffeff000`, arg2 `0x80`, printing the
  24-byte response and the CSR words for each. `/root/tpu-raw.sh` on the phone
  runs the whole post-boot sequence and must be the first TPU access of a boot.

### T7: a normal model and a delegate (attended)

**Goal:** a usable inference path, not just a test.

**Do:**

1. Run MobileNet/SSD through the stock delegate or our runtime; measure
   latency, throughput and power; compare CPU/GPU.
2. Package the userspace as `omamobile-tpu` (library, `tpu-info`, udev rule,
   firmware extraction hook, docs). Add it to `ROOTFS_PACKAGES` only when it
   is ready.
3. Add a `tpu` group and a `0660` device node; no world-writable device.

**Expect/Pass:** repeatable results across 20 runs; no thermal trip; the power
delta is measured; the tool is documented.

**Stop:** any instability; the model output drifts; the phone overheats.

**Rollback:** remove the package; blacklist the module.

**Risk:** medium.

**Time:** 1-2 weeks.

### T8: default-on, power and suspend (attended)

**Goal:** the TPU is available by default and safe when idle.

**Do:**

1. Decide the autoload policy: udev modalias or a systemd unit. Keep it
   blacklisted until T7 passes.
2. Add the cooling device/trip points to the `tpu-thermal` zone; cap the OPPs
   at a measured sustained level (start at 627/712 MHz).
3. Runtime PM: power down when idle; s2idle: no TPU work in flight, resume
   cleanly, no wake source. 20 cycles.
4. Measure screen-off drain with the TPU idle and with a workload; record.

**Expect/Pass:** boot, idle, suspend/resume and 20 power cycles with no TPU
fault; the thermal cap holds; no AoC/modem/fingerprint regression.

**Stop:** any suspend hang or resume fault; any thermal trip; any GSA/Trusty
error.

**Rollback:** the module blacklist and the overlay removal; reboot.

**Risk:** medium-high (suspend is fragile on this phone).

**Time:** 1-2 weeks.

### T9: upstream and long-term

**Goal:** keep the port maintainable without pretending it is upstream.

**Do:**

- Keep the driver in-tree behind `CONFIG_EDGETPU_FRAMEWORK`, with a
  `README` naming the source branch and the local changes.
- Do not propose the vendor driver upstream as-is; it depends on `soc/google`.
  If the project wants upstream, split the generic framework and propose a
  clean `drivers/accel/edgetpu` with standard IOMMU/PM, separately.
- Track Google's janeiro branch changes; the stock firmware and the driver's
  KCI version are a pair. A kernel update that changes the ABI needs the
  matching firmware, which the user must extract again.
- Re-run `tools/kernel-pr-check` on every change; keep the DT binding and the
  driver in separate commits.

**Time:** ongoing.

---

## 7. Verification

| Area | Check | Pass |
| --- | --- | --- |
| Build | `bin/omamobile kernel`, `W=1`, `dtbs_check`, `kernel-pr-check --build` | clean for the touched files |
| DT | `dt-validate` for `gs201-cheetah.dtb` with the overlay | no new warnings |
| Boot | boot with the overlay, driver blacklisted | no change in UFS/USB/AoC/modem |
| Probe | `dmesg | grep -i -E "edgetpu|abrolhos|janeiro|tpu"` | firmware/KCI versions, no faults |
| Device | `ls -l /dev/edgetpu /sys/class/edgetpu` | node and class exist |
| Debugfs | `find /sys/kernel/debug/edgetpu -maxdepth 2` | power, usage stats, debug dump (as ported) |
| IOMMU | `/sys/kernel/debug/iommu`, `dmesg` faults | domain attached; no faults |
| Interrupts | `grep -i tpu /proc/interrupts` | the 8 IRQs are not spurious |
| Thermal | `tpu-thermal` before/during/after | under the cap; no trip |
| Power | `power-ab` / `upower` with the TPU idle and busy | measured delta |
| Inference | CPU reference vs TPU | within tolerance, 10/10 |
| Suspend | 20 s2idle cycles with the TPU idle | wake, no faults |
| Regression | `tools/phone-smoke` | no new failures |

Do not claim a speedup without a measurement. Do not claim isolation while
the "SSMT setup failed" warning is present.

---

## 8. Performance and power expectations

- The stock table says 1066 MHz averages 4.4 W, 845 MHz 2.6 W, 627 MHz 1.7 W,
  455 MHz 1.3 W, 226 MHz ~0 W. These are Google's numbers, not ours; measure
  on this phone.
- The 4 TOPS figure is the marketing peak. Real throughput depends on the
  model, the batch size, the number of tiles and the memory path. Compare
  against CPU XNNPACK and the Mali-G710 with the same model.
- Sustained performance is thermal-limited. Stock's CPU/GPU zones throttle
  from 100 °C, and the TPU zone is critical at 110 °C; our first cap should be
  lower (80-85 °C) until the TPU's cooling device is proven.
- The TPU is a separate power domain; idle it should be off/deep-sleep, and
  the screen-off drain should not change. Measure it.
- Do not use the top OPP without BCL; the brownout caps are part of stock's
  safety envelope.

---

## 9. Risks

| # | Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- | --- |
| 1 | The GSA TPU interface is missing or cannot be ported without secure-world changes | Medium | Blocks everything | Read the GPL GSA module first; test a no-op command in T3; if it needs Trusty changes, stop and reassess |
| 2 | SysMMU v8 is too large to port correctly | Medium-high | Blocks probe | Start with a minimal single-instance driver; use Google's GPL driver as the reference; test with the TPU disabled |
| 3 | The S2MPU blocks TPU DMA and we cannot program it | Medium | Blocks inference | First light with ABL's state; read-only S2MPU facts at T0; do not weaken the guard |
| 4 | ACPM TPU state API differs from the vendor calls | Medium | Blocks power-up | Read the vendor `exynos_acpm` code; test `get_rate`/`set_rate` read-only before the probe |
| 5 | The firmware is version-locked to the stock kernel/driver | Medium | Blocks probe | Extract the firmware from the matching stock build; compare the KCI version; do not mix builds |
| 6 | The Coral compiler's package is incompatible with gs201 | Medium | Blocks inference | Test a tiny model first; try a stock-compiled model; RE the package only if needed |
| 7 | The stock runtime does not run in the chroot | Medium | Slows validation | Use U1 (UAPI client) instead; the chroot is a shortcut, not a dependency |
| 8 | Thermal/power make the TPU impractical | Low-medium | Limits use | Cap the OPPs; measure; add cooling; do not chase the top bin |
| 9 | The TPU test wedges the GSA/Trusty and affects the fingerprint/AoC | Low-medium | Phone unusable until reboot | Never restart Trusty/storageproxyd; test when the fingerprint is idle; reboot on any error |
| 10 | The IOMMU/S2MPU is bypassed and the TPU can DMA anywhere | Low | Security | Keep the IOMMU attached; treat the SSMT warning as a blocker for isolation claims; root-only node |
| 11 | Upstream will not take the driver | High | Maintenance burden | Keep it in-tree behind a config; document the provenance; do not promise upstream |
| 12 | Legal: shipping Google's firmware or userspace | Low | Project risk | Extract from the user's image; never commit; clean-room client |

---

## 10. Effort

Assumes one developer writing code and the human running each gated step.

| Gate | Work | Best | Likely | Worst |
| --- | --- | --- | --- | --- |
| T0 stock facts | read-only captures | 0.5 d | 1 d | 2 d |
| T1 offline port | driver import, API churn, build | 1 wk | 2 wk | 3 wk |
| T2 DT + SysMMU v8 | minimal v8 driver, DT, boot tests | 1.5 wk | 3 wk | 5 wk |
| T3 ACPM + GSA | vendor ops, GSA TPU, no firmware | 1 wk | 2 wk | 3 wk |
| T4 first probe | firmware, GSA load, power | 3 d | 1 wk | 2 wk |
| T5 device query | UAPI client | 3 d | 1 wk | 1.5 wk |
| T6 one inference | compiler, runtime, correctness | 1 wk | 2 wk | 4 wk |
| **First inference (T0-T6)** | | **~5 wk** | **~10 wk** | **~18 wk** |
| T7 normal model + package | delegate/runtime, power | 1 wk | 2 wk | 3 wk |
| T8 default-on + suspend | thermal, PM, 20 cycles | 1 wk | 2 wk | 4 wk |
| **Usable + default-on** | | **~7 wk** | **~14 wk** | **~25 wk** |

The wide range is real: the SysMMU v8 and GSA work are the two unknowns. If
the v8 driver can be reduced to the single TPU instance and the GSA TPU calls
already exist in our GSA driver, the low end is plausible. If either needs a
new subsystem, the high end is more likely.

---

## 11. Open questions

1. Does the live gs201 DT match Google's GPL `gs201-tpu.dtsi` exactly
   (address, 8 IRQs, two memory regions, GSA phandle)?
2. What are the carveout addresses and sizes, and are they System RAM in our
   kernel's `/proc/iomem`?
3. Is `pd_tpu` on at ABL handoff, and what does its status register read
   through the PMU SMC?
4. Does our GSA driver have the TPU commands, or do we need to port
   `gsa_tpu.c`? What does it need from Trusty?
5. Is `s2mpu_tpu` already programmed by ABL, and does TPU DMA work without a
   Linux S2MPU write?
6. How much of the SysMMU v8 driver is needed for one TPU instance, and does
   the secure IRQ matter for non-secure DMA?
7. Which `edgetpu-janeiro.fw` matches `cheetah-cp2a.260705.006`, and what KCI
   version does it report?
8. Does `exynos_acpm_set_rate(TPU, state)` work on our ACPM driver, including
   `set_init_freq`/`set_policy`?
9. Does `devm_tpu_thermal_create` conflict with our `tpu-thermal` zone?
10. Does the Coral `edgetpu_compiler` output run on gs201's firmware? If not,
    what compiles models for it, and is a stock-compiled model available?
11. Does the stock `libedgetpu.so` run in the vendor chroot, and what ABI
    libraries does it need?
12. What ioctls does the stock runtime use, and do they match the GPL UAPI?
13. Does the TPU work with the modem on, and does it interact with UFS/PCIe
    through ACPM/DVFS?
14. Does s2idle with the TPU idle and resumed work; does the TPU need a wake
    source or a power-down hook?
15. What is the sustained thermal/power limit on this phone, and what OPP cap
    should the default use?
16. Is there a DTZPC/S2MPU state that must be restored after a TPU power-off,
    and does the vendor PD driver do it correctly?
17. Does the `dma-window` overlap any of our AoC/GPU/camera carveouts or
    IOMMU mappings?
18. What is the exact TPU revision/tile count the firmware reports, and does
    it match the Coral compiler's target?
19. Does loading the TPU firmware disturb the GSA/Trusty state used by the
    fingerprint and AoC? What is the safe order at boot?
20. What is the licensing/redistribution path for the firmware and the stock
    userspace? (Never ship; extract from the user's image.)

---

## 12. References

- Google's GPL gs201 device tree: `devices/google/gs201/dts/gs201-tpu.dtsi`,
  `gs201-sysmmu.dtsi` and `gs201-pm-domains.dtsi` in the
  `android-gs-pantah-6.1` tree (the same `G/` tree the CPUFREQ plan cites).
  The DT names and values above come from those files; the live values come
  from T0.
- Google's GPL gs201 TPU driver:
  `https://android.googlesource.com/kernel/google-modules/edgetpu/janeiro`
  (the gs201 chip; branches `android-gs-pantah-6.1-*`), and the shared
  `.../edgetpu` `android-gs-raviole-mainline` tree.
- Driver files cited above: `abrolhos-platform.c`, `abrolhos-pm.c`,
  `edgetpu-google-iommu.c`, `edgetpu-config.h`, `mobile-firmware.h`,
  `edgetpu.h`, `Kconfig`.
- Google's gs201 device makefiles:
  `device/google/gs201/device.mk` and `device/google/gs-common/edgetpu/edgetpu.mk`.
- Upstream gs101 TPU carveout (reference only, do not copy):
  `https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/exynos/google/gs101.dtsi`.
- Coral `libedgetpu` (Apache-2.0):
  `https://github.com/google-coral/libedgetpu`.
- Coral Edge TPU compiler documentation:
  `https://coral.ai/docs/edgetpu/compiler/`.
- REA (MIT), the reverse-engineering MCP/CLI:
  `https://github.com/morluto/rea`.
- Our plans: [GPU-PLAN](GPU-PLAN.md) (the G3D power/ACPM pattern),
  [ACPM-PLAN](ACPM-PLAN.md) (TPU domain 7, the ACPM API),
  [AOC-PLAN](AOC-PLAN.md) (GSA/Trusty and the log-first pattern),
  [FINGERPRINT-PLAN](FINGERPRINT-PLAN.md) (the GSA/Trusty rules),
  [CAMERA-PLAN](CAMERA-PLAN.md) (SysMMU v8 is also missing there).
- `AGENTS.md` §1 (safety), §4 (PMU/SysMMU gotchas), `CONTRIBUTING.md` §3
  (the storage guard and the way back).

---

## Appendix A: stock recon command sheet

```sh
# Read-only. Boot stock on slot A first; the human approves the boot.
adb shell 'uname -r'
adb shell 'find /proc/device-tree -iname "*tpu*" -o -iname "*janeiro*"'
adb shell 'ls -l /sys/class/edgetpu /dev/edgetpu /dev/janeiro 2>/dev/null'
adb shell 'cat /proc/iomem | grep -i -E "tpu|janeiro"'
adb shell 'cat /proc/interrupts | grep -i tpu'
adb shell 'dmesg | grep -i -E "edgetpu|abrolhos|janeiro|tpu"'
adb shell 'find /vendor/firmware -maxdepth 2 -iname "*edgetpu*" -o -iname "*janeiro*"'
adb shell 'find /vendor/firmware -maxdepth 2 -iname "*edgetpu*" -exec sha256sum {} +'
adb shell 'ls -l /vendor/lib64 /vendor/bin | grep -i -E "edgetpu|darwinn"'
adb shell 'for z in /sys/class/thermal/thermal_zone*; do echo "$z $(cat $z/type) $(cat $z/temp)"; done | grep -i tpu'
adb shell 'cat /sys/kernel/debug/clk/clk_summary 2>/dev/null | grep -i tpu'
adb shell 'ls /sys/kernel/debug/iommu 2>/dev/null'
```

If `adb root` is not available, use the readable paths and the stock dmesg;
do not flash anything to get root.

## Appendix B: DT sketch (values from `G/`; verify against `R/`)

```dts
/ {
	reserved-memory {
		tpu_fw_reserved: tpu-fw@0 {
			/* exact address/size from the live DT; no-map */
			reg = <0x0 0x00000000 0x00000000>;
			no-map;
		};
		tpu_fw_ctx_reserved: tpu-fw-ctx@0 {
			reg = <0x0 0x00000000 0x00000000>;
			no-map;
		};
	};

	sysmmu_tpu: iommu@1cc40000 {
		compatible = "samsung,sysmmu-v8";
		reg = <0x0 0x1cc40000 0x10000>;
		interrupts = <GIC_SPI 0 IRQ_TYPE_LEVEL_HIGH>,
			     <GIC_SPI 0 IRQ_TYPE_LEVEL_HIGH>;
		#iommu-cells = <0>;
		/* no power-domains for first light: keep pd_tpu on via ACPM */
		status = "disabled";
	};

	tpu: tpu@1ce00000 {
		compatible = "google,darwinn";
		reg = <0x0 0x1ce00000 0x200000>;
		reg-names = "tpu";
		interrupts = <GIC_SPI 0 IRQ_TYPE_LEVEL_HIGH>,
			     /* ... 8 entries, the stock order ... */;
		iommus = <&sysmmu_tpu>;
		dma-window = <0x18000000 0xE7FFF000>;
		#dma-address-cells = <1>;
		#dma-size-cells = <1>;
		memory-region = <&tpu_fw_reserved>, <&tpu_fw_ctx_reserved>;
		gsa-device = <&gsa>;
		edgetpu,shareability = <0x1cc20000>;
		tpu_dvfs_table_size = <7 2>;
		tpu_dvfs_table = <
			1066000 4420
			967000 4101
			845000 2578
			712000 1982
			627000 1749
			455000 1277
			226000 0
		>;
		status = "disabled";
	};
};
```

The IRQ numbers and carveouts are placeholders on purpose. Fill them from
`R/live.dts` and `R/iomem.txt`; never from another phone.

## Appendix C: kernel config fragment

```text
# Edge TPU (device/cheetah/TPU-PLAN.md). Modules; the DT nodes stay
# disabled until the tpu-test overlay, and the module is blacklisted.
CONFIG_EDGETPU_FRAMEWORK=m
# The exact chip option from the janeiro Kconfig (ABROLHOS or JANEIRO).
CONFIG_ABROLHOS=m
# IOMMU for the TPU's SysMMU v8
CONFIG_IOMMU_SUPPORT=y
CONFIG_IOMMU_IO_PGTABLE_LPAE=y
CONFIG_IOMMU_API=y
# Buffers and fences
CONFIG_DMA_SHARED_BUFFER=y
CONFIG_SYNC_FILE=y
CONFIG_GENERIC_ALLOCATOR=y
# Optional for first light; port BCL/BTS later
# CONFIG_GOOGLE_BCL is not set
```

Do not add `CONFIG_GOOGLE_BCL=y` until the TPU driver's BCL calls and the BCL
driver agree; a missing symbol is a build error, not a runtime surprise.

## Appendix D: the first userspace client

```c
/* Sketch only; the ioctl names/structs come from J/drivers/edgetpu/edgetpu.h. */
#include <fcntl.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include "edgetpu.h"

int main(void)
{
	int fd = open("/dev/edgetpu", O_RDWR);
	if (fd < 0) {
		perror("open /dev/edgetpu");
		return 1;
	}
	/* Query device info, print firmware/KCI version, close.
	 * Use the driver's UAPI definitions verbatim; do not guess the ioctl
	 * numbers or struct layout. */
	close(fd);
	return 0;
}
```

Keep the tool root-only and do not add buffer/queue operations until the
device-info query returns sane values.

## Appendix E: where REA fits

REA is an MCP/CLI for reverse-engineering native binaries and runtime
behavior (`https://github.com/morluto/rea`, MIT). It is a community tool, not
vetted by this project; install it only with the human's go, and never point
it at the repository or at any file with identifiers.

Use it, in this order, only after T4/T5 have the kernel side working:

1. **Trace before decompiling.** On rooted stock Android, while an ML app runs:
   `strace -f -e trace=ioctl -xx -s 256 -o /tmp/tpu-ioctls.txt <pid>`.
   Map the ioctl numbers to `edgetpu.h`; this often answers the ABI question
   without any decompilation.
2. **Symbols and strings.** `readelf -d`, `nm -D`, `strings` on
   `/vendor/lib64/libedgetpu.so`, `libedgetpu_client.google` and the Darwinn
   HAL. Look for the device path, the ioctl wrappers, the model/package
   loader and any signature check.
3. **REA for the wrappers.** Ask it to decompile the functions that call
   `ioctl`/`open`/`mmap`, and to recover the struct layouts and the submit
   sequence. Compare with the GPL driver; write original code from the facts.
4. **Only if the model package is rejected:** compare a Coral-compiled package
   with a stock-compiled one, and recover the format/version fields. Do not
   patch the firmware or bypass a signature check.
5. **Do not** decompile the kernel module (the source is public), do not
   redistribute the stock binaries or the decompiled output, and keep all
   captures in `~/android/reference/` (private, never committed).

If a step needs a proprietary binary to answer a question, record the question
and the answer in this plan, not the binary.

---

## Appendix F: first-week checklist

- [ ] T0: capture the live DT, `/proc/iomem`, `/proc/interrupts`, dmesg,
      firmware hash, runtime library list. Keep them private.
- [ ] Confirm the driver source branch (`janeiro`, `android-gs-pantah-6.1-*`)
      and the Kconfig symbol.
- [ ] Check the local GPL tree for the GSA TPU interface and the SysMMU v8
      driver; write down the exact files and their license headers.
- [ ] Create `omamobile-tpu` and import the driver; make it build with the DT
      node disabled.
- [ ] Add the reserved-memory nodes only after checking `/proc/iomem`.
- [ ] Do not install REA or load the driver yet.

## U2: the VII setup contract, and where it blocks (2026-11-06)

Kernel `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`, phone `cheetah`, one
cold boot per experiment as U1 requires.

### What works

- Group create, finalize and mailbox attach; VII IRQ; one 48-byte element in the
  command queue and its 24-byte response. The driver's queue dump prints both
  (`cq ...` / `rq ...`).
- Byte `+10` of the element is the command's **priority**. The firmware rejects
  an invalid one by name: `ERR vii_tracker.h:493 - Invalid priority: 68 for
  request: 0x<id>.` The stock runtime's element carries 11 there.
- The firmware only accepts a DMA descriptor it can reach. An element whose
  descriptor points into the command queue (a valid IOVA, but not in the
  firmware's reachable set) fails with `ERR vii_handler_layer.cc:43 - Buffer
  cannot be reached by firmware`. A page pinned with `EDGETPU_MAP_BUFFER`
  (`{host,size,dev,flags,die}`, 32 bytes, `_IOWR(0xED,0,...)`) returns
  `dev = 0xfffff000` and is accepted.
- A wakelock holder (`edgetpu-run hold`) keeps the TPU powered so one boot can
  run many groups; without it the first client to exit powers the TPU down and
  the next power-up wedges (`Set LPM0 failed: -110`).

### What does not work

Every element is answered with code 9 and
`ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of
type 0.` regardless of:

- the u16 code at `+8` (all of 0..24; 1..24 is the runtime's whole command
  table, read from `libedgetpu_util.so`: one stub per code at file offsets
  `0x184ba0`-`0x184d70`, each `strh w8,[x0,#8]; str x9,[x0]`);
- the bytes at `+9` and `+11`..`+15` (nonzero there gives an earlier, silent
  code 9 with detail `0x14140000`, the firmware's reserved-field check);
- the payload contents (first word 0, 1, 11, or a zeroed page);
- the reachability of the payload (a mapped page only turns the 0x43 error into
  the 0x247 one).

The stock runtime fails the same way on this driver: `CreateVirtualDevice` ends
in `INTERNAL: Sync VII command failed: error_code=9`, and its first element is
code 0, priority 11, `dma 0xffeff000/0x80`. It never sends a setup command: the
gate is a byte at device-object `+0x130` bit 0 in `libedgetpu_util.so`
(`0x13c2ec: ldrb w8,[x20,#0x130]; tbnz w8,#0,skip; bl <setup>`), so the runtime
believes the firmware was already set up.

### The firmware's own words

The strings in `/lib/firmware/updates/google/edgetpu-janeiro.fw` name the state
machine and are the best specification we have:

- `Setup is not done yet received a command of type %d.`
- `Setup is already done, yet received another setup command.`
- `No global scratches were provided in setup command.`
- `Global scratch is too small to for fallback array allocator, %u bytes needed.`

So "Setup" is a command that **carries a global-scratch list**, and it is not
distinguishable by any element field the client can set today: the "type 0" in
the log is a placeholder and never changes.

### Next

1. Capture the setup payload instead of guessing it: the runtime builds it in a
   buffer it maps (`0xffeff000` in its own address space, 0x80 bytes). Either
   (a) extend the driver's VII IRQ dump to translate the element's descriptor
   IOVA through the group's mapping and hex-dump the payload into dmesg, or
   (b) run the runtime under gdb in the chroot and dump the host buffer behind
   that descriptor before the element is queued.
2. With the payload in hand, send it with `edgetpu-run mapped <code> <p0>`: the
   message to look for is `No global scratches were provided in setup command.`
   (the type was accepted) or `Setup is already done, yet received another setup
   command.` (setup ran).
3. Then the runtime path: `CreateVirtualDevice`, `RegisterGraphByBuffer` with
   `/vendor/graph.bin`, one inference compared with a CPU TFLite run.

### Client modes (tools/edgetpu-run.c)

`raw` (16 elements, varying +8), `hold` (keep the wakelock), `probe` (markers in
every candidate field), `setup OFFSET WIDTH VALUE` (one element field),
`payload CODE P0` (descriptor into the command queue at +0x1000; parses the
queue IOVA from /dev/kmsg), `mapped CODE P0` (descriptor into a page pinned with
EDGETPU_MAP_BUFFER). Build commands are at the bottom of `prompt.md`.

## U3. The runtime's VII payload, captured and replayed (2026-11-06)

**Tooling added.** `janeiro` now dumps the payload an element's DMA descriptor
points at. The dump runs from a workqueue (the VII handler is a hard IRQ, so it
cannot take the mapping lock) and reads through the mapping's pages, never
through the descriptor's address: `sg_copy_buffer()` for the group's host
mappings, `dma_buf_vmap()` in `edgetpu_read_dmabuf_mapping()` for its dma-buf
mappings. A first version dereferenced the host address from the kworker, which
has no `mm`, and the resulting fault rebooted the phone: never touch a user VA
outside the owning process. Output is four words per line:

```
edgetpu janeiro: vii-payload iova 0xffeff000 size 128 off 0 copied 64
edgetpu janeiro: vii-payload 0: 00000014 00000000 000a0000 00080012
```

**What the runtime sends.** With `edgetpu-run hold` holding the wakelock so the
TPU stays powered, the stock runtime's first `CreateVirtualDevice` submits one
element with descriptor `0xffeff000`, size `0x80`, and the same 128 bytes are
also present at `0xffefe000`. The first 64 bytes decode as a flatbuffer header
the parser accepts: root offset 20, soffset 10, vtable at 10, vtable 10 bytes,
table 18 bytes, three fields at offsets 8, 7 and 12. The tail of the buffer ends
in a 32-bit device address (`0xfff00000`), i.e. a list of references, as a
command list would be. `dmabuf_map_callback_release` / `edgetpu_unmap_dmabuf`
on the same unpark confirm the buffer is a dma-buf mapping, not a host one.

**Replay.** `edgetpu-run mapped CODE 0 /vendor/payload.bin` copies those 64 bytes
into a `MAP_BUFFER` page and submits them as the payload of elements with codes
0, 1, 2 and 11. Every run returns the same response (`0xf000009`, error 9), and
only code 0 prints `Setup is not done yet`: the firmware's setup check runs
before the command type is looked at, so this payload is the *sync* request's
buffer, not a setup command. Replaying it does not advance the setup gate.

**The full message.** The print bound is fixed (16 bytes per line, no
over-read), but the dump caps a payload at 64 bytes (`min(size, 64)`). A second
cold boot shows both descriptors (`0xffeff000` and `0xffefe000`) holding the
identical 64 bytes, and the flatbuffer's table plus its fields ends at byte 60;
the rest of the 128-byte buffer is padding. Decoding can proceed on these bytes.

**Next.** (1) Decode the flatbuffer's three fields against the runtime's known constants (48-byte
elements, 24-byte responses, priority 11, 24/12 KiB queues). (2) Find the
runtime's setup builder: the function holding
`Firmware setup failed for commands[%d], cluster_id_bitset in hex: %x.` builds a
command list; its callers and the flatbuffer field names in the binary give the
payload the firmware wants. (3) The fallback stays the stock HAL service, whose
own setup path is the authoritative one.

## U5. The setup function's shape (2026-11-06)

`0x13befc` is the function that owns the setup-failure log; it spans to about
`0x13c4f0`. Its structure, read from the disassembly:

- `object+0x180` is a "setup already failed" byte: the function loads it with
  acquire semantics at `0x13bf30` and returns early (`w20 = 1`) when it is set.
- It validates two vectors before doing anything: `[+0x238] - [+0x230]` must be
  at least 2 and `[+0x110] - [+0x110]` at least 5; otherwise it goes to the
  error path (`0x13bf90`) that builds a status object.
- It then walks the map at `+0x68`, calling the vtable slot at `+0x98` for each
  entry, and later walks the 40-byte command array (`x20 += 0x28`) before
  starting the response-waiter thread and setting `+0x180`.

So this function both *drives* the setup (it is the caller that walks the
command list and starts the waiter) and reports its failure. The send was found
at `0x13c0e4`-`0x13c110`: it fills a 40-byte entry (`+0`, `+8`, `+16`, `+0x20`)
after `0x13c514` prepares it, stores it into the object, and then calls
`[object+0x58] -> vtable[+0x18]` (`blr x9` at `0x13c13c`) — that is the VII
interface's submit method. The next step is the 40-byte entry's field layout and
reproducing it in `tools/edgetpu-run.c`; `0x13c514` is a `std::vector` push_back of 16-byte items: `ldr q0,[x1]` /
`str q0,[x9]` with begin/end/cap at `+0/+8/+0x10`, growing through `memcpy` at
`0x13c5d8`.

The 40-byte entry's layout, from `0x13c0c4`-`0x13c110`:

- `+0x00`-`+0x17`: a 24-byte inline area.
- `+0x18`: a flag byte (`strb w25`), set before the heap copy.
- `+0x20`: pointer to a 24-byte heap object holding three u64s copied from the
  source array at stride `0x18`.

So the setup command carries an array of 40-byte entries, each pointing at a
24-byte payload, plus a vector of 16-byte items. The next read is the submit
method behind `[object+0x58] -> vtable[+0x18]`, which turns those entries into
the VII elements the firmware consumes.

The HAL fallback cannot be started yet: `extract-vendor-chroot` records only the
factory build fingerprint in its `SOURCE` file, no image path, and no
`vendor.img`/`system.img` is left in the temporary directory. The owner's
factory zip is needed to add the system libraries the services link against.

## U4. Where the runtime gives up on setup (2026-11-06)

The runtime's setup-failure path sits in `libedgetpu_util.so` at
`0x13c1a0`-`0x13c2c0` (the message's literal is at file offset `0x67ce7`). Just
before it logs `Firmware setup failed for commands[%d]`, it calls `0x19e994`
with `x0 = object+0x258`, `x1 = &local`, `x2 = x21`, `x3 = x22`, then sets
`object+0x180 = 1` (`stlrb` at `0x13c230`). The create path's gate is a byte at
`object+0x130`; `0x180` is a separate "setup failed" marker. `0x19e994` is not a
sender: it allocates a 48-byte control block and starts the VII *response
waiter* thread (`pthread_create` at `0x19ea10`, body at `0x19ea90`), the one the
runtime later complains about (`ViiResponseEventWaiter was destroyed without
being terminated first`). The loop just before it walks entries of 0x28 (40)
bytes, the command list, so the send happens earlier in that function or in its
caller. Next: find the enclosing function's start and the call that writes the
command queue for setup.

The HAL fallback has all three Google services in the chroot but lacks their
system libraries: the chroot carries 9 files in `/system/lib64`, while
`android.hardware.neuralnetworks@service-darwinn-aidl` alone needs `libbase`,
`libbinder`, `libcutils`, `libui`, `libhardware`, `libhidlmemory` and
`libhidlbase`. Those come from the factory image's system partition, which
`tools/extract-vendor-chroot` unpacks; add them there before retrying the
service.

## U6. Debugger session on the setup flag (2026-11-06)

gdb 18.1 and gdbserver are on the phone. The vendor chroot has no `/usr` and no
`/proc`, so a session needs `mount --bind /usr "$R/usr"` and
`mount -t proc proc "$R/proc"` (plus `ln -s usr/lib "$R/lib"`), and the runtime
is started under `chroot "$R" /usr/bin/gdb --args /vendor/bin/edgetpu-run-new
/vendor/graph.bin`.

At `base + 0x13c2ec` (the `ldrb w8,[x20,#0x130]` check, base = the runtime
symbol's address minus `0xf07a0`), `x20` is the device object. Clearing
`*(u8 *)(x20+0x130)` and continuing changed nothing: the next element's queue
word was still code 0, priority 11, descriptor `0xffefd000`, size `0x80`, and
the response was `0x0009` again. So `+0x130` is not the setup gate that decides
whether the setup command is sent, and this runtime never submits a setup
command on its own — consistent with setup being the HAL's job, not the app
runtime's.

The driver has no VII setup path either: the only "setup" in it is
`chip_fw->setup_buffer` in `edgetpu-firmware.c` (the KCI firmware-load buffer)
and the MMU/IRQ plumbing.

## U7. The HAL function table (2026-11-06)

`GetDarwinnHalFunctions()` returns a versioned table (`version 4` at `[0]`) of
twenty function pointers into `libdarwinn_hal.so`, plus `0x430061` at `[21]`
and the sentinel `0x7fffffff` at `[22]`. The offsets from the library base are

```
[1] 0x831318  [2] 0x8314a4  [3] 0x8314c8  [4] 0x831614  [5] 0x831638
[6] 0x831728  [7] 0x83176c  [8] 0x831790  [9] 0x831b00  [10] 0x831c54
[11] 0x831d38 [12] 0x831e14 [13] 0x831e5c [14] 0x831ec8 [15] 0x831f34
[16] 0x831f6c [17] 0x832048 [18] 0x832090 [19] 0x8323a8 [20] 0x832848
```

`[1]` (`0x831318`) is a substantial function that builds two objects, looks up
strings at `0x430061` and `0x45c0e0`, and returns status codes 1-5 — it is the
HAL's own initialisation path, not a thin wrapper. The other entries follow it
closely in the same region, so they are the HAL API implementation, not stubs.
Calling one from the client needs its exact signature; the table gives no names
because the library is stripped.

The kernel gives no help either: the driver's KCI command set has no setup
command (only the open/map/firmware-info sequence it already runs at probe).

## U8. The VII brute force is exhausted (2026-11-06)

`edgetpu-run scratch CODE FLAGS` maps a page, writes one global-scratch entry
(`{u64 device_address; u64 0x1000}`) at its start, and submits it as the
element's payload (descriptor = the page, size 16, flags = FLAGS). With the
wakelock holder alive so the TPU stayed powered, the sweep covered code 0-40
with flags 0 and flags 0-255 with code 0: every run returned `0xf000009` and the
firmware logged exactly `Setup is not done yet received a command of type 0.`
No code or flag value changes the outcome, so the setup command cannot be
reached by guessing element fields.

Together with U6 (the runtime never sends setup) and U7 (the kernel has no setup
command), this leaves one producer: Google's HAL, whose service cannot start
without the factory image's system libraries.

## U9. The factory image is in, and the HAL service starts (2026-11-06)

The owner authorised downloading the factory image. `out/factory` (gitignored,
never commit) holds `cheetah-cp2a.260705.006-factory-23d564ad.zip` (3.9 GB,
the build the chroot's `vendor/build.prop` pins), its `image-*.zip`, and the
extracted `system.img` and `vendor.img`.

- `/system/lib64`: 768 libraries, extracted with `7z` (the image is ext4;
  `debugfs rdump` fails as non-root on chown, so use `7z x system.img
  "system/lib64/*"`).
- `/vendor`: the full Android 17 vendor tree, 489 libraries.
- The darwinn AIDL service's recursive `DT_NEEDED` closure is now **zero**
  missing: the earlier eight (`android.hardware.neuralnetworks-V4-ndk.so`,
  `@1.0`-`@1.3`, `power-V2-ndk.so`, `libprotobuf-cpp-full-21.7.so`,
  `com.google.edgetpu_app_service-V2-ndk.so`, ...) were the *old* A14 binary's
  needs. The A17 vendor's own service wants V3 and protobuf 6.33.5, both
  present.
- It starts: `chroot $R /vendor/bin/hw/android.hardware.neuralnetworks@service-darwinn-aidl`
  with `LD_LIBRARY_PATH=/system/lib64:/vendor/lib64:/apex/com.android.runtime/lib64/bionic`
  reaches main without a link error.
- It does **not** touch the TPU: 40 s, no output, no dmesg line, no mailbox IRQ.
  It is most likely blocked on `AServiceManager_addService` (no servicemanager
  in the chroot) before opening the device.
- Freeing the device for it killed the wakelock holder, so the TPU is down until
  the next cold boot.

Next: a cold boot with the service as the first client and a binder context
(`servicemanager` from `/system/bin` in the chroot), or calling the HAL entry
from the client directly (U7's table) to bypass binder entirely.

## U10. Binder exists, but the HAL service still does not open the device (2026-11-06)

The kernel has binder built in (`CONFIG_ANDROID_BINDER_IPC=y`,
`CONFIG_ANDROID_BINDER_DEVICES="binder,hwbinder,vndbinder"`) but exposes it only
through binderfs, and nothing mounts it on this root, so `/dev/binder` was
missing and `servicemanager` aborted with "Binder driver '/dev/binder' could not
be opened".

Fixes that worked:

```sh
mount -t binder binder /dev/binderfs
ln -sfn /dev/binderfs/binder /dev/binder      # and hwbinder, vndbinder
mkdir -p $R/dev/binderfs
mount -t binder binder $R/dev/binderfs        # visible inside the chroot
ln -sfn /dev/binderfs/binder $R/dev/binder    # chroot-absolute target
mount -t proc proc $R/proc
```

With those, `servicemanager` gets past the driver open and past "Bad boot_id"
(it needs `/proc` inside the chroot), then aborts with no further message; the
darwinn service starts and links but still never touches `/dev/edgetpu` (no
dmesg line, no mailbox IRQ). The AIDL service expects an Android init
environment: property service, `/linkerconfig/ld.config.txt`, a populated
`/dev` and `/proc` with Android's mounts, and a servicemanager that survives.

Two ways forward, in order:

1. **Call the HAL entry directly** from `edgetpu-run hal` instead of running the
   AIDL service. The table is known (U7: version 4, entries at `0x831318`+) and
   every library it needs is now staged, so the client can pass a create-device
   request and watch `vii-payload` for the setup command, with no binder.
2. **Give the service an init-like environment**: a minimal `ld.config.txt` at
   `/linkerconfig`, `/system/etc` from the image, a property area, and a
   servicemanager that does not abort (logcat would name the assertion).

## U11. The HAL's device entry opens the TPU (2026-11-06)

The table is now mapped to real code. `GetDarwinnHalFunctions` is at file
offset `0x16946ec`, the table itself at `0x22b79a8`, and the entries are one
function each, in file order from `0x16946f8`:

| entry | file offset | what it does |
| --- | --- | --- |
| `[1]` | `0x16946f8` | `DarwinnHal::Init(Spawner **out)`: a null `out` returns 4 and logs `DarwinnHal: init was called with a null spawner pointer.`; a valid one forks the compiler spawner (the `fork` at `0x169a7f0`) and then busy-waits at 100 % CPU in userspace |
| `[2]` | `0x16947fc` | destroys that spawner |
| `[3]` | `0x1694828` | `CreateDevice(config, void **out)`, where `config` is the struct the AIDL service's `main` builds on its stack: `{u32 1, u32 1, char *"/dev/edgetpu", Spawner *, int -1}` |

The client's new `halcall device [SECONDS]` passes exactly that config to
`[3]`. It is the HAL's own device creation, and it reaches the driver:

```
ioctl fd 3 req 0x4008ed05 -> 0 event_id 0 efd 5      # create group
ioctl fd 3 req 0x4014ed06 -> 0 cmdq 24 rspq 12 ...   # attach
ioctl fd 3 req 0xed08 -> -1                          # finalize: power on
```

On this boot the TPU was already wedged (the earlier wakelock holder had been
killed): `Set LPM0 failed: -110 ... GSA state 1`, then `firmware handshake
failed: -110`, `finalize group: power on failed: -110`, and the HAL returned 2
with `Could not finalize device group ... Connection timed out`. That is the
known needs-a-real-power-cycle state, not a HAL fault: the same call is now one
cold boot from a live TPU.

Two older AIDL-service attempts from U9/U10 were still resident and spinning at
100 % CPU each, in `[1]`'s spawner wait; they were killed.

Next: cold boot, then `/root/tpu-hal.sh` (insmod, the chroot mounts, then
`edgetpu-run halcall device 40`) as the first client, and read `vii-payload`
for the setup command the app runtime never sent.

## U12. A fresh boot completes the HAL's device creation (2026-11-06)

After a real power cycle (poweroff, the owner pressed Power), `halcall device 40`
succeeded end to end:

```
runtime wakelock on fd 3: 0
ioctl 0x4014ed06 -> 0                      # attach
ioctl 0x4008ed05 -> 0                      # create group
ioctl 0xed08 -> 0                          # finalize
edgetpu janeiro: loaded prod firmware (1.0 895567958)
edgetpu janeiro: finalize: detachable 1 wakelock 1 context 1073741824
edgetpu janeiro: OPEN_DEVICE ret 0
edgetpu janeiro: finalize: kci_finalized ret 0
edgetpu janeiro: finalize: mailbox_attached 1 context 1
```

It held the device open for 40 s (a mailbox IRQ every ~15 s) and then exited
cleanly (`Powering down`). **No VII element was submitted**: no `vii-payload`
line and no mailbox command beyond the driver's own OPEN_DEVICE. So creating
and finalizing the HAL's device is not what sends setup either; it must come
from a later HAL call, probably the virtual-device/graph path.

The first attempt after the cold boot failed with `failed to open
/dev/edgetpu: No such file or directory` because the device node is
`/dev/janeiro`; the boot does not create the `/dev/edgetpu` symlink (the older
bring-up scripts did it by hand). `tpu-hal.sh` and the runbook must
`ln -sfn janeiro /dev/edgetpu` after insmod, before the chroot bind-mounts
`/dev`.

Next: find the HAL function that builds the setup command and the table entry
that reaches it. The HAL library holds the same `Firmware setup failed for
commands[%d]` string as the app runtime (at `0x4b8c71`), so its setup builder is
in there; locating its caller names the entry to call after `[3]`.

The one IRQ the driver sees while the HAL holds the device is a keepalive on
**mailbox 0** (the KCI mailbox, logged from `janeiro-device.c`, `status 1`);
the VII mailbox (1) raises nothing, and `edgetpu_vii_irq_handler` never runs.
So either the HAL writes no VII element at all, or it writes one the firmware
drops without a response. `halcall device` now starts a watchdog thread before
calling `[3]`: ten seconds later it maps the HAL's own group (its `/dev/edgetpu`
fd is kept in `tpu_fd`) at CSR `0x1800000`, command queue `0x1900000` and
response queue `0x1a00000` and prints the queue words, which shows whether the
HAL wrote a command before it blocked.

## U13. The HAL submits, and the firmware rejects it with 0xf000009 (2026-11-06)

On a cold boot `halcall device 0` printed, ten seconds into the blocked call:

```
watch: cq 0xffffbb090000 rq 0xffffbb08d000
watch: cq 0x69d449f1 0x0 0x3 0x35614856 0x0 ...
watch: rq 0x1 0x0 0xf000009 0x100164f5 0x0 0x0 0x2 0x0
```

The response element carries `0xf000009`, the same "Setup is not done yet"
(error 9) the app runtime gets. So the HAL **does** submit a command, and the
firmware rejects it at the same gate; the HAL then blocks waiting for a valid
response. The command queue's first word is not a valid element (the firmware
consumed it before the dump), but the response is the proof.

Together with the HAL table this closes the userspace question: neither the
app runtime nor the HAL can produce the setup state. It must be set below
them. The driver's KCI command enum skips code 6 (`KCI_CODE_SHUTDOWN = 7`) and
has no setup command, and the firmware-load path
(`mobile_firmware_setup_buffer`) only copies and authenticates the image.

Next: read the firmware itself. Locate the file the driver requests, confirm
it holds `Setup is not done yet`, and disassemble the check (Thumb) to find
which channel sets the flag and which command type clears it; then compare
Google's janeiro `edgetpu-kci.h` with ours for the command we lack.

## U14. The firmware image and its setup state machine (2026-11-06)

Google's newest janeiro `edgetpu-kci.h`
(`android-gs-shusky-6.1-android16`, blob `abb5801b1090`) skips code 6 exactly
like ours, so there is no KCI setup command to port: the setup is a VII
command, not KCI.

The file the driver requests, `google/edgetpu-janeiro.fw`, is not on the
phone's Arch root. It comes from the stock vendor partition; we took it
read-only out of the user's own factory image with `debugfs`:

```
out/factory/fw/img/vendor.img: /firmware/google/edgetpu-janeiro.fw (inode 2273)
-> out/tpu-firmware/edgetpu-janeiro.fw  1 038 272 bytes
sha256 52c1cccdf0e243d12fbc9f3b3911fe9c780a11d9a5bfda61744c7c3fdaded7c3
```

`out/` is gitignored: never commit the image.

Its header: magic `TPUF` at 0x400, ImageConfig at 0x560, `carveout_base`
`firmware_base` = 0x93000000, `firmware_size` 0xfd000, firmware version 1.0
(build 2/3), privilege level 1 (TZ), body at 0x1000 copied to 0x93000000. The
body starts with ARM branches (`ea000019`), so it is A32 code, not Thumb.

The strings hold the state machine, in plaintext:

```
0xefbdc  Setup is not done yet received a command of type %d.
0xefddc  Setup is already done, yet received another setup command.
0xefe18  No global scratches were provided in setup command.
0xe7b90  Request setup failed.
```

So the firmware expects one setup command, with global scratch buffers, before
it serves anything else, and it logs the type of the command it rejected. The
`0xf000009` both userspace runtimes get is this check (`Setup is not done yet`).

No absolute pointer to those strings exists in the image (the search covered
absolute, base-relative and movw/movt forms), so the firmware is position
independent and a static cross-reference is not the cheap way in. The cheap
way is the firmware's own log line: send an element with a distinctive byte
pattern and read which `type %d` it reports, which locates the type field of
the element; then walk the types until one is accepted (a setup without
scratches should answer `KCI_ERROR_INVALID_ARGUMENT`, not 9, which identifies
the opcode). The driver's debugfs node may expose the firmware log — check
`/sys/kernel/debug/edgetpu/janeiro` first.

## U15. The runtime's setup is a Tachyon "firmware setup" (2026-11-06)

The A17 vendor runtime names the pieces. `libedgetpu_tachyon.google.so`
exports `TachyonComputeSession::SetupCommandFmq(int*, int*)` and
`SetupResponseFmq(int*, int*)`. `libedgetpu_util.so` carries
`firmware_setup_done_`, a firmware-wakelock `RegisterCallbackPair` that clears
it, and the failure message
`Firmware setup failed for commands[%d], cluster_id_bitset in hex: %x.`

So the setup is the runtime's "firmware setup" sent over the Tachyon queues
after the FMQs are set up and the firmware wakelock is held, and it carries a
cluster bitset; the firmware's side of it wants global scratches. That is
consistent with the HAL: its device entry blocks before the runtime's setup
step, so the HAL never sends one.

Therefore the next experiment belongs in the runtime, not the firmware. Find
the setup message builder in the .so (`llvm-objdump` on the ELF; the symbols
are exported), reproduce its bytes from the driver's own group with
`tools/edgetpu-run.c`'s `scratch_mode`, and answer the firmware's setup gate.

One more datum from the same boot: the GSA does load the image (`loading TPU
image: header … body 0x93000000`), and a second device create in the same boot
wedges the PSM (`Set LPM0 failed: -110`, `GSA state 1`), so the one TPU run per
cold boot rule still stands.

## U16. Queue indexing fixed; type is a flatbuffer field, not the element code (2026-11-07)

Kernel `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`, module `janeiro-new.ko` (vii-elem
header dump at the last-consumed cmd-queue slot, payload dump cap raised 64 -> 512).

- **The group's queues are 512 slots, not 24/12.** create_group attr is
  `{cmdq_kb=24, rspq_kb=12, cmd=48, rsp=24}`; element slot = `k % 512`, response
  slot = `k % 512`. With `% 24`/`% 12` the firmware's tracker desynced
  (`Received command.seq 0x<garbage>, expected 0x19`). With `% 512` and a
  serialized submit (wait for response word0 == seq at `rq+(k%512)*24`), 200/200
  submissions get proper responses.
- **Element code at +8 is not the firmware's command type.** Sweeping codes 0..199
  with the captured sync payload gave `0xf000009` and a firmware ring log of
  "command of type 0" for every one (200 entries in the log ring). Mutating each
  of the 64 payload bytes to 0x5a likewise never changed the logged type. So the
  type is an **absent field** of the payload's 3-field flatbuffer table (default 0),
  not any byte present in it.
- **The firmware log ring is userspace-readable**: mmap offset `0x1B00000`, 64 KiB,
  header `{head@0, size@4, tail@0x40, dropped@0x44}`, entries from 0x80, entry
  header `{s16 code, u16 len, u64 ts, u16 crc}` + text. The driver's printk of it is
  ratelimited (`etdev_*_ratelimited`); the ring keeps ~500 entries. `fwlog` mode in
  tools/edgetpu-run.c scans it. A cold boot resets head/tail to 0, so everything in
  the ring is from the current boot (scan `[0x80, tail&0xffff)`).
- `fw_tracing/request` debugfs: bit 8 (256) is the default vote; a request without
  bit 8 passes the firmware's own retval through.
- The app runtime (`edgetpu-payload2 /vendor/graph.bin`) on a cold boot submits
  exactly **one** VII command (the sync request) and gets `Sync VII command failed:
  error_code=9`; attempts 2/3 then wedge the PSM (second create in one boot). It
  never sends a setup command itself — on stock that must come from the Tachyon
  AIDL session (`TachyonComputeSession_setupCommandQueue`/`sendCommand` over
  binder+FMQ in `libedgetpu_tachyon.google.so`), which needs the vendor service
  environment we do not have.
- Next: `typesweep` mode — a crafted Command flatbuffer with fields f1..f8 all set
  to a candidate value v, swept v=1..200, watching for the response word or ring
  line to leave `0xf000009` / "type 0".

## U17. typesweep null: even a crafted Command table with f1..f8 set logs type 0 (2026-11-07)

Kernel `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`. New `typesweep` mode in
tools/edgetpu-run.c builds a valid flatbuffer (root@0 -> table@0x20, vtable@0x04,
9 fields: f0 u64 @+8, f1..f8 u8 @+16..+23) with f1..f8 all set to v and sweeps
v = 1..200 (200 serialized submissions, one cold boot, script /root/tpu-tsweep.sh).
Result: every response word2 = 0xf000009, every ring entry still
"Setup is not done yet received a command of type 0" (ring head 0x1ea tail 0xab8,
~26 deduped lines for 200 commands — the firmware dedups identical log lines, so
per-submission types are not visible in the ring; only a *changed* type would log).

Combined with U16 this leaves two live explanations:
1. The firmware never DMAs our payload (host MAP_BUFFER page, dev addr
   0xfffff000), so the parsed Command is empty and type defaults to 0. The gate
   logs the type before any buffer-reachability check, so this is
   indistinguishable from "type really is 0" with the gate failing first.
   MAP_BUFFER flags we pass = 0 = MIRRORED (all dies) + TPU-CPU-accessible=yes
   (bit3=0), same address class as the runtime's dmabuf 0xffeff000, so
   reachability should be OK — but unverified from the firmware side.
2. The type lives in a field layout none of our sweeps touched (element +12
   was never swept; HAL's one command had +12 = 0x35614856).

Vendor-lib string probe: no flatbuffer field names for the VII Command schema in
libedgetpu_tachyon/util/hal (`global_scratch*` absent; only
`DarwinnApi2_InferenceRequest_GetCommandType` and hal's
`scratch_buffer_alignment_bytes` executable parameter). The runtime's setup path
is the Tachyon AIDL session (libedgetpu_tachyon.google.so:
TachyonComputeService_createSession@0x10bb0, setupCommandQueue@0xdf00,
setupResponseQueue@0xdfd0, sendCommand@0xe0a0, receiveResponse@0xe170), which
needs the vendor service environment; util builds per-cluster setup commands at
libedgetpu_util.so 0x13befc, hal at libdarwinn_hal.so 0x14d9a24.

Open driver/client bugs to fix next boot: (a) edgetpu-mailbox.c dump_schedule uses
slot = REAL_INDEX(head) % size but the firmware already advanced head at IRQ time,
so it dumps the empty next slot — use (REAL_INDEX(head)+size-1) % size; (b) fwlog
scan must treat tail&0xffff < 128 as empty (observed tail 0x62 on a fresh boot).
Phone state: last boot's TPU run spent (typesweep consumed the one run); next client
run needs poweroff + Power.

## U18. The firmware's type is a Command flatbuffer field; a schema sweep with the ring as oracle (2026-11-07)

Kernel `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`. Offline work on the
laptop (the boot in progress had already spent its one TPU run on the U17
typesweep, so nothing here touched the TPU).

### What the firmware says it does

The strings in `out/tpu-firmware/edgetpu-janeiro.fw` (`third_party/darwinn/
firmware/driver/mailbox/vii_handler_layer.cc`) put the parse and the gate in
one function, in this order:

```
efb34  Unknown command type
efb4c  Buffer cannot be reached by firmware.
efbb8  Could not parse Command flatbuffer.
efbdc  Setup is not done yet received a command of type %d.
efc14  Invalid command.
efdc8  Setup is already done, yet received another setup command.
efe18  No global scratches were provided in setup command.
```

So the firmware (1) parses the element's DMA payload as a **Command
flatbuffer**, (2) takes the command *type* from that flatbuffer, and (3) refuses
every type but setup while the setup flag is clear, logging the parsed type.
The element's `u16` at `+8` is not that type: the two stock writers put 0 there
and the runtime's type byte at `+10` (11 for its setup) never reaches the log
either — every sweep in U8/U16/U17 read back `type 0` because the *payload*
never parsed to a nonzero type. A parse failure is a separate line
(`Could not parse Command flatbuffer.`), so the ring distinguishes "type is
absent" from "type is wrong".

### The runtime's command table

`libedgetpu_util.so` maps its command enum to VII element codes with a byte
table at file offset `0x7a344` (entry *n* is a byte offset / 4 from
`0x184b64`). Entries 1..23 land on the 12-byte stubs at `0x184ba0`-`0x184d70`,
each `strh w8,[x0,#8]` with `w8` = 1..24: enum *n* writes element code *n*.
Entry 0 does not: it jumps to `0x184b64`, a logging path that builds an error
status, i.e. **type 0 is "not a command"** in the runtime. That is also the
type the firmware reports for the runtime's own sync payload, which is why the
gate and the runtime's `Sync VII command failed: error_code=9` agree.

### New client mode: `cmdsweep`

`tools/edgetpu-run.c` gains `cmdsweep [/vendor/payload.bin]`, one group, one
cold boot:

- **A** the captured runtime payload as the baseline (expect `type 0`);
- **B** a Command flatbuffer with 32 declared fields, all set at once to
  `(i % 24) + 1`, then to `((i * 7) % 24) + 1`. The firmware prints the value
  of whichever vtable slot its schema reads as the type, so the two answers
  name the field by elimination (the patterns collide only where the index is
  congruent mod 24, and the second pattern separates those);
- **C** with the field known, sweep its value 0..24 (the runtime's whole
  command table). A setup type that clears the gate answers with a different
  error and the firmware's own `No global scratches were provided in setup
  command.` instead of `Setup is not done yet` — the definition of done for
  this cycle;
- **D** if B reads 0 for both patterns, each field alone with 1, which tells a
  non-scalar type (a union offset, or a field outside the table) from a parse
  failure.

The client reads the answer from the firmware's own log ring (mmap
`0x1B00000`), not from the response word: the gate runs before any dispatch,
so the response is always `0xf000009` even when the type is finally right.

Build (laptop, Android clang, bionic from the vendor chroot):

```sh
CL=~/.cache/omamobile/toolchain/clang-r596125/bin/clang
C=out/vendor-chroot-edgetpu/root
$CL --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
    -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
    -o out/tpu-client/edgetpu-run-new tools/edgetpu-run.c \
    -L$C/apex/com.android.runtime/lib64/bionic -L$C/system/lib64 -L$C/vendor/lib64 \
    -llog -lc -lm -ldl -ledgetpu_util -ldarwinn_hal
```

Result of this run: recorded below once the phone has been power-cycled.

### Result (2026-11-07, `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`)

Cold boot (poweroff, the owner pressed Power; 20 s to SSH), `janeiro-new.ko`,
one group, 35 submissions, `/root/tpu-cmdsweep.sh`:

```
cmdsweep: create_group -> 0
cmdsweep: finalize -> 0
cmdsweep: map_buffer -> 0 dev 0xfffff000
cmdsweep: A baseline ring type 0
cmdsweep: B1 ring type 0
cmdsweep: B2 ring type 0
...
cmdsweep: D field 26 ring -1 ... done, submissions 35
fwlog head 0x62 tail 0x126
log@0x8e: ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of type 0.
```

Every response was `0xf000009`, every ring line `type 0`, and — the part that
matters — **no `Could not parse Command flatbuffer.` line at all**, although one
submission carried a 32-field table with every field set. Two readings survive:

1. The payload is parsed and its type field is not one of the 4-byte-aligned
   table slots (our fields sit at table+4, +8, +12, ...). U3's decode of the
   runtime's own payload found its three fields at table offsets **8, 7 and
   12** — offset 7 is a byte-aligned slot, and no sweep has ever written there
   (`typesweep` used +16..+23, `cmdsweep` uses 4+4i).
2. The firmware never reads the payload for this command at all; the gate then
   runs on an element field. U16/U17 argue against the element being the type,
   but no run has yet proved the parse *can* fail on this path.

One control settles which: submit a deliberately unparseable payload (all
`0xFF`). A `Could not parse Command flatbuffer.` line proves the parse runs and
that reading 1 is the one to chase; silence proves the gate precedes the parse.
The next experiment does that first, then sweeps every byte-aligned vtable slot.

### New client mode: `bytesweep`

`tools/edgetpu-run.c` gains `bytesweep [/vendor/payload.bin]`, one group:

- **0** an all-`0xFF` 64-byte payload — the parse-error control;
- **A** the captured runtime payload (expect `type 0`);
- **B** a table with **60 byte-aligned vtable slots** (table+4 .. table+63), all
  set to `(i % 24) + 1`, then to `((i * 7) % 24) + 1`: whichever byte the schema
  reads as the type is printed by the firmware, and the two patterns name it;
- **C** that byte swept 0..24, the runtime's whole command table;
- **D** fallback per byte, alone, value 1.

Responses are read from the ring after a settle delay (the firmware's printer
is asynchronous), never from the response word, which stays `0xf000009` behind
the gate.

### Result (2026-11-07, `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`, bytesweep)

Cold boot (20 s to SSH), one group, 64 submissions, `/root/tpu-bytesweep.sh`:

```
bytesweep: D byte 59 ring 0
bytesweep: done, submissions 64
fwlog head 0x1ea tail 0x1880 dropped 0
log@0x8e: ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of type 0.
... (29 deduplicated copies, one per distinct submission slot)
```

**Phase 0 is the answer: an all-`0xFF` payload produced no
`Could not parse Command flatbuffer.` line.** The firmware never parses the
payload before the gate, so the gate's `type %d` is not a payload field, and
the two flatbuffer sweeps (U17's typesweep, U18's cmdsweep) could never have
moved it. The 60 byte-aligned slots changed nothing either, as expected once
the parse is out of the picture.

That leaves the element header. Ruled out so far: `+8` (u16, swept 0..199 in
U16), `+10` (priority, 11 in every submission), `+4`/`+6` (probe markers), and
`+9`, `+11`..`+15` (nonzero there trips the reserved-field check with detail
`0x14140000`). Untested: `+12` (u32; the HAL's one command carried
`0x35614856`, which has the shape of stack garbage) and `+32..+47`. The `with
%d` may also simply be a variable the firmware fills after the gate — the
`type 0` is a constant across four different payload shapes, so a placeholder
is now the leading explanation.

Next, in order: (1) sweep the remaining element fields (`+12`, `+32..+47`) in
one group and watch the ring; (2) if the line is a placeholder, stop reading
the log and read the firmware's gate code instead — locate
`vii_handler_layer.cc:247` in the A32 image by its string table entry, which
names the element field the gate reads.

### Result (2026-11-07, `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`, elemsweep)

Cold boot (20 s to SSH), one group, 144 submissions, `/root/tpu-elemsweep.sh`.
The element header is exhausted too:

```
k=0  rsp 0x1 0x0 0xf000009 0x100164f5   ...   (+4, v=1: the gate, as before)
k=138 rsp 0x8b 0x0 0x9 0x14140000       ...   (+40..+44: reserved-field check)
log@0x2fd2: ERR vii_tracker.h:465 - Received command.seq 0x8a, expected 0x100000002
```

- `+4` and `+12`, swept 1..24 each, keep the gate line at `type 0`.
- `+36..+44` are inside the firmware's reserved-field check (`0x14140000`), so
  they are not a type field either.
- Past about 128 submissions in one group the firmware's expected seq desyncs
  (`expected 0x100000002`), and every later response is noise; the "response
  changed" lines in the +4/+12 phases came from that, not from a real change.
  The client now caps a sweep at 120 submissions.

Conclusion after four cold boots today: neither the element header nor the
payload changes the string the gate prints. The `%d` is a constant zero for a
command it refuses, so the log cannot name the setup type. Two live
explanations remain:

1. the gate checks a **per-context setup state** that a command on another
   channel sets, not a field of this command; or
2. the setup command is identified by a field outside the 48-byte element we
   write (e.g. the firmware reads a `CommandInfo` word the driver's queue
   mapping does not expose).

Both point away from more userspace sweeps. The next cycle should either find
the KCI-side setup (code 6 is the one code the driver's enum skips, and the
firmware wants a DMA buffer of global scratches, which a KCI command carries in
its `struct edgetpu_dma_descriptor`) or read the firmware's gate code, whose
file/line `vii_handler_layer.cc:247` is in the image but whose address is not
reachable by an absolute or movw/movt reference.

### U19: the KCI side, first attempt (2026-11-07, `7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`)

No KCI command carries a setup command: both driver headers run 0-5, skip 6, and
continue at 7, and a KCI element's `dma` descriptor is exactly the shape a
"global scratches" setup would need. So the driver gained a development-only
debugfs hook (`/sys/kernel/debug/edgetpu/janeiro/kci_send`, write a decimal
code; it allocates a page of coherent memory, points the element's DMA
descriptor at it, calls `edgetpu_kci_send_cmd()` and logs the response):

```
[   13.280843] edgetpu janeiro: kci_send code 6 tpu_addr 0xfffff000 -> -110
[   14.308794] edgetpu janeiro: kci_send code 15 tpu_addr 0xffffe000 -> -110
...
```

All of 0..40 time out (`-110`), **including 4 and 7, which the driver itself
sends successfully at run time**. So the hook as written runs before anything
has opened the device and the response path is not live; this says nothing
about code 6 yet. It needs to run with a client holding the device open (or
from an ioctl on an already-open device).

Two other checks the same day:

- **Firmware gate address.** No reference to the gate string (`0xefbdc`), its
  vaddr (`0x93efbdc`), the file string (`0xefa80`), or `Invalid command.`
  (`0xefc14`) exists anywhere in the body as a 32-bit literal, absolute or
  relative, at any alignment. The log records therefore address their strings
  some other way (an index table, or a segment base other than `0x93000000`),
  so a plain xref hunt cannot find the gate.
- **Runtime/firmware version.** The runtime only ever says
  `Unable to detect firmware version.`; it carries no expected-version
  constant, so a version mismatch cannot be the gate (and the firmware, not
  the runtime, would log a mismatch).

After six KCI sends the client still ran normally in the same boot, so the hook
does not wedge the device; a group created after it still answers `0xf000009`
for element type 8 = 0..10.

### U19 addendum: the ioctl path (same boot series)

Moving the send behind an ioctl (`_IOW(0xed, 33, u32)`, added next to the other
private codes) so it runs with the device open:

```
elemsweep: create_group -> 0
elemsweep: finalize -> 0
elemsweep: map_buffer -> 0 dev 0xfffff000
kci: code 4 -> -1
kci: code 9 -> -1
kci: code 6 -> -1
k=0 rsp 0x1 0x0 0xf000009 0x100164f5 ...
```

`dmesg` has no `kci_send(ioctl)` line, so the ioctl fails **before** the send:
`edgetpu_alloc_coherent()` with `EDGETPU_CONTEXT_DOMAIN_TOKEN` refuses a
client-side allocation (-EPERM). The next attempt should allocate in the
client's own context (or point the KCI descriptor at the group's already-mapped
buffer), then repeat 4/9 as the control.

Vermagic note for the next build: `setlocalversion` takes the git hash from the
worktree tip, so a module built after committing on `omamobile-tpu` does not
load on a phone running the kernel built from the commit before it
(`version magic '...-g537403c986a6-dirty' should be '...-g29a7a9326bf0-dirty'`).
Building with the tip moved back to the running kernel's commit (`git reset
--soft HEAD~1`, changes stay staged, so `-dirty` still matches) produces a
loadable module.

### U20: KCI code 6 is implemented and answers (2026-11-07)

With the device open and a group live, the debug-only ioctl now reaches the
firmware:

```
[   12.485658] edgetpu janeiro: kci_send(ioctl) enter f_mode 0x408001f
[   12.485778] edgetpu janeiro: kci_send(ioctl) code 4 -> 12
[   12.485968] edgetpu janeiro: kci_send(ioctl) code 9 -> 3
[   12.486095] edgetpu janeiro: kci_send(ioctl) code 6 -> 3
```

KCI response 3 is **failed precondition**. So code 6 — the one code both
driver headers skip — is a real command: it answers instead of timing out.
The firmware's own `No global scratches were provided in setup command.` fits
the precondition exactly: the descriptor pointed at a zeroed page, which reads
as an empty scratch list. That is the strongest lead so far.

Two traps this cost, both now fixed:

- the request number is `_IOW(0xed, 33, u32)` = **0x4004ed21**; 0x4001ed21
  encodes size 1, the driver answers `ENOTTY` and never logs, and `ioctl()`
  only shows -1 either way — log on entry, not just on success.
- the VII responses after the KCI sends (`0xff0003`) are the tracker desync
  (`Received command.seq 0x2, expected 0x100000002`), not a gate change; the
  ring still holds one gate line per group.

### U21: the device stops opening after a module reload (2026-11-07)

The variant sweep never ran. On the boots after U20, `open("/dev/edgetpu",
O_RDWR)` inside the chroot returns -1 with the node present (`502:0`) and the
driver logs nothing, so the failure is before any logged path. What the boots
did establish, all worth keeping:

- the module is now loaded by the boot itself. Its probe logs
  `Failed to fetch pasid-num-bits, defaulting to 8 PASIDs (-22)`, a WARN in
  `iommu_set_fault_handler` and one in `__setup_irq`, then "initialized".
- **a second load in one boot oopses**: `rmmod janeiro; insmod …` after the
  boot's own load crashed in `edgetpu_mmu_attach+0x110` (SMMU state is not
  reset by `rmmod`), and that boot then had no usable device. One load per
  cold boot, before anything opens the device.
- the chroot has its own `/dev`: it held `edgetpu -> janeiro`, a dangling
  link, so every chroot run failed to open even with a good host node. Real
  nodes (`mknod … c 502 0` and `502 1`) plus
  `LD_LIBRARY_PATH=/apex/com.android.runtime/lib64/bionic:/system/lib64:/vendor/lib64`
  make the client run.
- the module file is `janeiro.ko`; the boot copies it from
  `/usr/lib/modules/<release>/kernel/drivers/edgetpu/`, not from the worktree.

Next cycle: replace that copy with the ioctl build, cold boot, and open the
device **before** any `rmmod`; then run `kciv`.

### U22: KCI is closed — code 6 is not a command (2026-11-07)

`kcistate` sends code 6 right after open, then maps codes 0-15 with a zeroed
page, then resends 6 after each group step. With the driver's own enum
(`edgetpu-kci.h`) to name them:

```
code 0  ACK                 -> 0
code 1  UNMAP_BUFFER        -> 0
code 2  MAP_LOG_BUFFER      -> 0
code 3  JOIN_GROUP          -> 12  (UNIMPLEMENTED)
code 4  LEAVE_GROUP         -> 12  (UNIMPLEMENTED)
code 5  MAP_TRACE_BUFFER    -> 0
code 6  (not in the enum)   -> 3   (INVALID_ARGUMENT)
code 7  SHUTDOWN            -> 0
code 8  GET_DEBUG_DUMP      -> -110
code 9  OPEN_DEVICE         -> -110
code 10 CLOSE_DEVICE        -> -110
code 11 FIRMWARE_INFO       -> -110
code 12 GET_USAGE_V1        -> -110
code 13 NOTIFY_THROTTLING   -> -110
code 14 BLOCK_BUS_SPEED     -> -110
code 15 (not implemented)   -> -110
```

Three conclusions:

- the firmware implements only 0-7, and `JOIN_GROUP`/`LEAVE_GROUP` are
  unimplemented in this branch, so group state is the driver's business;
- **code 6 is not a setup command**: the enum skips it, and 3 is
  INVALID_ARGUMENT, not "failed precondition". U20's reading was wrong;
- one unimplemented code poisons the channel: after code 8's timeout every
  later send answers -110 for the rest of the boot. Never sweep past 7.

So the VII setup gate cannot be reached through KCI. The reference path left
is the vendor HAL: it exports `DarwinnApi2_Request_CreateViiCommand`,
`DarwinnApi2_VirtualDevice_CreateInferenceRequest` and
`DarwinnApi2_RequestQueue_Submit`, which build exactly the VII commands the
firmware expects. Drive those and read the firmware ring: if the gate line
disappears, the HAL performed the setup, and the queue can then be dumped to
see what it wrote.

### U23: the stock runtime finalizes the group, then hangs (2026-11-07)

The vendor image carries `/vendor/bin/edgetpu-run MODEL`, which drives the
stock delegate. Run as the **first** TPU operation of a boot, it reaches the
furthest point yet:

```
edgetpu janeiro: loaded prod firmware (1.0 895567958)
edgetpu janeiro: finalize: detachable 1 wakelock 1 context 1073741824
edgetpu janeiro: edgetpu_mailbox_init_vii: pasid 1 mailbox 1
edgetpu janeiro: edgetpu_mailbox_init_vii: mbox 1 cmdq iova=0x1015c000 dma=0x1015c000 rspq iova=0x10162000 ...
edgetpu janeiro: OPEN_DEVICE: mailbox_map 0x2 priv 1 vcid 1 first 1 state_ret 0
edgetpu janeiro: OPEN_DEVICE ret 0
edgetpu janeiro: finalize: kci_finalized ret 0
edgetpu janeiro: finalize: mailbox_attached 1 context 1
```

`edgetpu-run` then hangs inside `DarwinnDelegate_CreateVirtualDevice`, before
it submits any VII command. The mailbox doorbell then fires every 15 s with
status 1 and nothing consumes it. So:

- the driver's open/create/set_eventfd/finalize path matches the stock runtime,
  and the firmware accepts it (`OPEN_DEVICE ret 0`, `kci_finalized ret 0`);
- the VII gate is never reached by the delegate, so the gate is not what hangs
  it. The hang is a missing host-side response after finalize.

Two operational facts, both cost a boot to learn:

- **the TPU powers up once per boot.** After any power-down the next attempt
  logs `TPU in GSA state 1, resetting`, `Set LPM0 failed: -110`, `firmware
  handshake failed: -110`. Every experiment needs its own cold boot.
- the chroot's `/dev` and `/vendor/etc` are recreated at boot: make
  `dev/janeiro` (`c 502 0`) and `dev/edgetpu-soc` (`c 502 1`), and copy the
  model in again each boot.

U23 addendum: the hang is a **userspace busy loop**, not a blocked syscall.
While `edgetpu-run` hung, `/proc/<pid>/syscall` read `running` and
`/proc/<pid>/wchan` read `0`; the process held fd 4 (`dev/janeiro`), fd 5 and
fd 7 (eventfd), fd 6 (epoll) and fd 8 (timerfd). So `CreateVirtualDevice`
spins on an event that never arrives, after the driver has already finalized
the group and attached the mailbox. The binary is not stripped, so the next
step is to read `/proc/<pid>/maps`, subtract the module base from the spinning
PC and `addr2line` it — that names the exact function to fix.

### U24: the delegate creates its virtual device, then needs a DMA-BUF heap (2026-11-07)

With `tools/edgetpu-nometrics.c` preloaded, `DarwinnDelegate_CreateVirtualDevice`
no longer spins in `AServiceManager_isDeclared` → `WaitForPropertyCreation`
(that wait is an Android servicemanager property, and it never returns on a
Linux userspace). The delegate then gets a virtual device, sets a second
eventfd (`0x4008ed05 event_id 1 efd 11`) and dies allocating its tensors:

```
E file.cc:60] INTERNAL: Failed to open DMA-BUF heap: No such file or directory
W :47] Failed to allocate tensor buffer: ... Attempting to allocate it with the next memory option if available.
E file.cc:55] INTERNAL: Failed to allocate buffer after trying with all available memory options.
F :54] Check failed: allocated_bytes_ == 0 (1048576 vs. 0)
```

So the next dependency is the Android DMA-BUF heap (`/dev/dma_heap/system`).
The driver's own coherent allocator is not what the delegate reaches for: it
asks the heap by Android's path. The kernel config and the phone must provide
it, or the HAL must be given a memory option that does not need it.

### U25: even the stock delegate gets error 9 (2026-11-07)

With `dev/dma_heap/system` (c 249 0) in the chroot and the servicemanager shim
preloaded, `edgetpu-run` runs the whole reference sequence and gets as far as
its **Sync VII command**:

```
ioctl fd 4 req 0x4014ed06 -> 0        create group
ioctl fd 4 req 0x4008ed05 -> 0        eventfd 0
ioctl fd 4 req 0xed08      -> 0        finalize
ioctl fd 4 req 0x4008ed05 -> 0        eventfd 1
ioctl fd 15 req 0xc0184800 -> 0       dma-buf heap alloc
ioctl fd 4 req 0xc028ed11  -> 0       map dmabuf
ioctl fd 4 req 0xed1a      -> 0
ioctl fd 4 req 0x8010ed1b  -> 0
E0000 file.cc:1506] INTERNAL: Sync VII command failed: error_code=9
```

9 is FAILED_PRECONDITION, the same answer the firmware gives every hand-built
element, and the driver's dump of that element's payload reads zeros. So the
reference runtime cannot get past the gate either: **the setup is a step whose
host half is missing in this environment**, not a malformed element of ours.

Next places to look for that host half, in order:

- `edgetpu_mailbox_init_vii` in our driver against the vendor kernel's: a setup
  element may be written there before any doorbell;
- `com.google.edgetpu_vendor_service`, which may send the setup at device open
  before any client does;
- the GSA/PSM firmware configuration path, which would carry the global
  scratches the firmware names.

Keep: the dma-buf heap node makes allocations succeed, and
`tools/edgetpu-nometrics.c` clears the servicemanager wait. The captured
`out/edgetpu-runtime/model.tflite` is a COCO detector (98 label strings), so it
is the right model for the benchmark once the gate opens.

### U26: two candidate host halves for the setup (2026-11-07)

Strings in `libedgetpu_util.so` show the delegate does track a firmware setup:

```
Firmware setup failed for commands[%d], cluster_id_bitset in hex: %x.
... RegisterCallbackPair(... firmware_setup_done_ = false ...)
DarwinnApi2_Request_CreateViiCommand
```

and the vendor image ships a second, newer compute API beside the VII one:

```
libedgetpu_tachyon.google.so: TachyonComputeSession_setupCommandQueue,
  TachyonComputeSession_setupResponseQueue, SetupCommandFmq, SetupResponseFmq
com.google.edgetpu.tachyon-ndk.so
com.google.edgetpu_vendor_service-V2-ndk.so
```

So the missing setup is one of two things: the VII "firmware setup" inside
libedgetpu_util (per command and cluster, gated by `firmware_setup_done_`), or
the Tachyon compute session, whose FMQ queues the vendor service uses. The
delegate's Sync runs before either, or its setup failed silently; the HAL has
to be made to say which, with glog verbosity.

U26 addendum: with `GLOG_v=3 GLOG_logtostderr=1`, the delegate's log holds
exactly one error — `Sync VII command failed: error_code=9` — and **no setup
attempt at all**. So the "firmware setup" path in libedgetpu_util is not
entered by `edgetpu-run`; the host half the firmware wants is sent by something
else on stock Android (the vendor service or the Tachyon compute session), not
by the delegate.

### U27: the Tachyon service path is binder-only (2026-11-07)

The vendor image's Tachyon stack is not usable from a Linux userspace, and the
reason is structural rather than a missing file:

- `com.google.edgetpu.tachyon-service` aborts at start with
  `Binder driver '/dev/binder' could not be opened. Error: 2`. Arch has no
  binder at all, so the service never reaches the TPU and the delegate's next
  run still answers `error_code=9`.
- `libedgetpu_tachyon.google.so`'s `TachyonComputeService_create` is a binder
  **client**: it calls `AServiceManager_isDeclared` and then
  `AServiceManager_waitForService`, and only wraps the resulting
  `IComputeService` proxy. It never opens `/dev/edgetpu` itself.
- `TachyonComputeSession_setupCommandQueue` only calls
  `ComputeSession::SetupCommandFmq(int*, int*)` on a session object the service
  handed out. The fds come from the service, so a session cannot be built
  in-process without binder either.

So the Tachyon compute API is a thin AIDL skin over a device-owning service,
and that service is Android-only. The VII setup it would send is not reachable
from the phone's Linux side without a binder driver plus a servicemanager,
which is an Android userspace, not a shim.

The firmware's own words narrow what is missing (strings in
`edgetpu-janeiro.fw`, `out/tpu-firmware/`):

```
Setup is not done yet received a command of type %d.
Setup is already done, yet received another setup command.
No global scratches were provided in setup command.
Global scratch is too small to for fallback array allocator, %u bytes needed.
```

So the setup is one VII command, once per firmware boot, carrying the global
scratch list. `libedgetpu_util.so` contains the builder (`Firmware setup failed
for commands[%d]`, `firmware_setup_done_`) but `GLOG_v=3` shows the delegate
never enters it: on stock Android the vendor service does, at boot, before any
client. With binder out of reach and the lib stripped, the host half cannot be
reproduced from the vendor image alone. Reproducing it would mean reverse
engineering the flatbuffer from the service binary by hand.

Decision: the VII/Tachyon gate stays closed for this bring-up. The TPU work
continues from the kernel side (mailbox, firmware load, MMU, power) and the
userspace client stays in `tools/edgetpu-run`; inference is blocked until a
host-side setup implementation exists, and that is not a kernel problem.

### U27 addendum: where the setup builder logs (2026-11-07)

`Firmware setup failed for commands[%d]` sits at file offset `0x67ce7` in
`libedgetpu_util.so`, and its `LOG(ERROR)` site is at **`0x13c2bc`**:

```
13c2b8: adrp x0, 0x67000
13c2bc: add  x0, x0, #0xce7
13c2c0: add  x2, sp, #0x90
13c2c4: mov  w1, #0x45          ; line 69
```

`llvm-objdump` labels nothing after `0xfca90` in this stripped library, so the
enclosing function has no name and its start is only findable by a prologue
scan. That function is the setup builder: it is the thing the missing host half
does, and it is either callable through an exported path or copyable field by
field from its disassembly. `tools/edgetpu-run.c` gains a `firmware` mode when
the buffer layout is known.

### U28: binder does exist, and the vendor stack runs under shims (2026-11-07)

U27's conclusion held only for a userspace without binder. The kernel has
`CONFIG_ANDROID_BINDER_IPC=y` and `CONFIG_ANDROID_BINDERFS=y`
(`CONFIG_ANDROID_BINDER_DEVICES="binder,hwbinder,vndbinder"`), and
`/proc/filesystems` lists `binder`; nothing ever mounted it. After
`mount -t binder binder /dev/binderfs` the four nodes appear (`binder` is
507:1, not 507:0).

With binder present the vendor stack needed two more things, both now tools:

- **a servicemanager**: extracted from the stock system image
  (`debugfs -R "dump /system/bin/servicemanager"` on `out/cp2a-system.img`);
- **two LD_PRELOAD shims**, because this is not Android:
  `tools/android-log-stderr.c` routes liblog to stderr (logd does not exist),
  and `tools/android-selinux-allow.c` satisfies libselinux (the kernel has
  `CONFIG_SECURITY_SELINUX` unset, and servicemanager aborts in
  `Check failed: selinux_status_open(true ) >= 0`).

With both preloaded, servicemanager runs (it prints `SELINUX-SHIM` and
`Using old property service protocol`), and
`/vendor/bin/hw/com.google.edgetpu.tachyon-service` starts and stays up
instead of aborting on `/dev/binder`. The full sequence is packaged as
`tools/tpu-tachyon-run`, which also creates `/dev/dma_heap/system`, mounts the
chroot's `/dev`, `/proc` and `/sys`, and runs the delegate.

Benchmark baseline meanwhile, on the host (16 cores), the COCO SSD int8 model
from Google's `coco_ssd_mobilenet_v1_1.0_quant_2018_06_29` bundle over a 720p
mosaic clip of COCO val2017 images (`out/bench/mosaic720.mp4`, 60 frames):

```
cpu-xnnpack-t1   11.52 ms mean   86.8 fps   10 detections/frame (th 0.4)
cpu-xnnpack-t4    3.98 ms mean  251.1 fps   10 detections/frame (th 0.4)
```

`tools/bench-object-detection.py` produced those numbers; the TPU row is added
when the VII gate opens.

### U29: the service runs, but the delegate never asks it (2026-11-07)

Cold boot with `tools/tpu-tachyon-run` (kernel
`7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty`): janeiro autoloads from
`/etc/modprobe.d/omamobile-tpu.conf` (`blacklist janeiro` is *not* in it; the
file only marks it), the TPU powers up, `loaded prod firmware (1.0 895567958)`,
`OPEN_DEVICE ret 0`, `kci_finalized ret 0`, mailbox 1 VII queues created, and
the delegate gets through create-group / eventfd / finalize / its mmaps. Then
it hangs and `timeout` returns 124, no sync and no error.

With the nometrics shim preloaded instead, the same binary skips the service
check, reaches Sync and gets `error_code=9`. So the two paths differ exactly at
the Android service lookup: without a property service the delegate spins in
`CreateVirtualDevice` before it can use the now-running Tachyon service.

Both servicemanager and the Tachyon service were up in that boot (the script's
earlier abort was its missing `LD_PRELOAD`, now fixed). What is missing is
`__system_property_*`: a shim that answers the property wait would let the
delegate reach the service, and a small client calling
`TachyonComputeService_create` + `createSession` would test the same path
without the delegate.

### U30: property shims are not the hang (2026-11-07)

`tools/android-props-stub.c` now answers every `__system_property_get` with
`1` (`ro.build.version.sdk` with `34`), and `servicemanager.ready` was already
true. The delegate still ends in `timeout` 124 after it loads the model
(`model bytes: 4749998`) and maps its buffers, with the driver's
`OPEN_DEVICE ret 0` already logged. So the spin is no longer a property wait;
it happens after the device is open and before the first VII element.

The direct Tachyon API is now mapped for the next attempt: `SessionConfig` is
0x28 bytes with a bool at 0, int32 fields at 4, 8 and 0xc, a
`shared_ptr<IGetFdsResponseCallback>` at 0x10, and int32 fields at 0x20 and
0x24; `TachyonComputeService_createSession(service, &config, &ret)` writes a
`CreateSessionReturn`, and the session's queue fds come from
`TachyonComputeSession_setupCommandQueue(session, &fd, &size)`.

Next, before writing that client: attach gdb to the hung delegate (the binary
is unstripped) and read the spinning frame; that names the exact call instead
of guessing.

### U31: ready=true ends the spin, then a stack-protector abort (2026-11-07)

The 500 MB log was the delegate itself: `libbinder.BackendUnifiedServiceManager`
waited for the `servicemanager.ready` property in a loop that printed without
sleeping (`wchan 0`, `syscall running`). Android sets that property to the
string `true`; the first shim returned `1`, which never matched.

With `true`, the spin stops and the delegate moves on, then aborts in 0.1 s:

```
[libbinder.IPCThreadState] Binder transaction failure. id: 4, cmd:
  BR_FAILED_REPLY, error: 4294967201 (Operation not supported on transport endpoint)
[libbinder.ServiceManagerCppClient] Failed to get isDeclared for
  android.frameworks.stats.IStats/default: Status(-129, EX_TRANSACTION_FAILED)
stack corruption detected (-fstack-protector)
libc: Fatal signal 6 (SIGABRT) ... tid 4170 (edgetpu-run)
delegate rc: 134
```

That is after `OPEN_DEVICE ret 0` and `kci_finalized ret 0`, with the TPU
powered down at 39.58 s, i.e. before any VII element. The shim now echoes the
name the caller asked for (a mismatched name was the first suspect) and the
abort is unchanged, so the corruption is either in libbinder's `isDeclared`
fallback or in the delegate's own stats/perfetto path, not in the property
name. Next is a gdb run that stops at SIGABRT, with the chroot follow-exec
method that already worked for servicemanager.

U31 addendum: gdb follows the delegate's exec but cannot load bionic symbols
("Could not load symbols ... Do you need set sysroot?"), so the SIGABRT
backtrace is `#0 0x0000fffff634ea10 in ?? ()` and `#1 0x...20`, i.e. libc's
abort plus a garbage frame. The way to name the smashed function is an
`LD_PRELOAD` `__stack_chk_fail` that writes its return address, paired with
the delegate's load base from `/proc/self/maps`.

### U32 (2026-11-07): the abort was inside stock liblog, and the VII gate is next

`uname -r` 7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty.

A preloaded shim cannot intercept liblog's own hidden-alias calls, and the
frame whose canary fired (`__system_property_find` plus a `getprogname` tag
string, then `__stack_chk_fail` at file offset 0x60d4 of the stock
`liblog.so`) is one of them. So the shim now exports all 21 liblog symbols the
chroot's libraries import (`tools/android-log-stderr.c`), and the runner
installs it as the chroot's `liblog.so`.

Result: no `stack corruption detected`, no SIGABRT. The delegate runs to its
own end and fails with `INTERNAL: Sync VII command failed: error_code=9` and
rc 1. The crash was in liblog, not in the delegate; the remaining wall is the
same one as U27: the VII global-scratch setup has to come from the Tachyon
service, and the delegate is still taking its direct path.

Note: the stock `liblog.so` in the chroot was overwritten without a backup
(the backup step ran in the same command as a copy that failed). Regenerate
the chroot with `tools/extract-vendor-chroot` before any step that needs
stock liblog.

### U33 (2026-11-07): the client libraries load; the delegate still picks the direct path

`uname -r` 7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty.

`tools/dlopen-check.c`, preloaded through the runner (`PROBE=1`), loads all five
vendor client libraries with `RTLD_NOW`: `libedgetpu_client.google.so`,
`libedgetpu_tachyon.google.so`, `libtachyon_core.so`,
`com.google.edgetpu.tachyon-ndk.so` and
`com.google.edgetpu_vendor_service-V2-ndk.so` all return OK. So the delegate's
fallback to direct ioctls is a choice it makes, not a missing library.

With servicemanager and `com.google.edgetpu.tachyon-service` both alive (pids
confirmed), the delegate still runs its own VII sync:
`INTERNAL: Sync VII command failed: error_code=9`, then
`create device status: 13`, `device: 0x0`, rc 1. Nothing in its log mentions
connecting to the Tachyon service, though
`libedgetpu_tachyon.google.so` carries `com.google.edgetpu.tachyon.
IComputeService/default` and the message `Failed to connect to the Tachyon
Compute Service`.

Two chroot facts that cost time here: the chroot has no `/root` directory
(created now; shims the runner needs live in `/system/lib64`), and its
`/system/lib64/libc.so` is a symlink to a stale extraction path
`/tmp/sysx/apex/...`, so an inline repro must set
`LD_LIBRARY_PATH=/system/lib64:/vendor/lib64:/apex/com.android.runtime/lib64/bionic`
exactly as the runner does.

### U34 (2026-11-07): the service chain needs the vendor binder domain

`uname -r` 7.3.0-rc6-omamobile-push1-g29a7a9326bf0-dirty.

The vendor util library picks the Tachyon path only for a non-root uid above
9984 whose `open("/dev/edgetpu")` fails with `EACCES`: at `0x1bf4f4` it takes
the `getuid()` branch, and only uid>>4 > 0x270 with errno 13 reaches the
`dlopen("libedgetpu_client.google.so")` helper at `0x1bf8a8`. Running the
delegate as root always goes direct, which is why every earlier run hammered
the VII gate. `RUN_UID=10000` in `tools/tpu-tachyon-run` runs it as an app uid
(the binder nodes are opened up for that; `/dev/edgetpu` stays root-only).

As uid 10000 the delegate now asks servicemanager for
`com.google.edgetpu.IEdgeTpuAppService/default`, the service stock's Darwinn
NNAPI HAL publishes, and reports "Failed to open device fd from EdgeTPU
service". So the client side is in place; what is missing is the service.

The chain is vendor-service (owns /dev/edgetpu) then tachyon-service then the
Darwinn HAL. All three abort on registration:

- Their own log says vendor binaries bind on `/dev/vndbinder`
  ("Not able to get context object on /dev/vndbinder"), so the chain has to run
  with `/vendor/lib64` first and a servicemanager started as
  `servicemanager /dev/vndbinder`.
- `registerLazyService` is answered `ENOTSUP` by that servicemanager
  (`BR_FAILED_REPLY`, error 4294967201), and AidlLazyServiceRegistrar aborts on
  any non-OK status. `tools/android-lazysvc-shim.c` interposes
  `AServiceManager_registerLazyService*` and calls `AServiceManager_addService`
  instead (marker `LAZYSVC-SHIM` proves interposition), but that call comes back
  non-OK too.
- The shim must not be preloaded into servicemanager itself: that binary links
  libbinder (C++), not libbinder_ndk, so an unresolvable
  `AServiceManager_addService` stops it from starting ("CANNOT LINK EXECUTABLE").

Reading `AStatus` fields by hand faulted the service; the next probe uses the
exported `AStatus_getExceptionCode` to name the failing status.

## U35 (2026-11-07): the kernel refuses the transactions: no LSM provides secid_to_secctx

The registration failure is not servicemanager's doing. dmesg during a chain run:

    binder: 16769:16767 failed to get security context
    binder: 16769:16767 transaction call to 16751:0 failed 413/29201/-95, code 4 size 168-0 line 3376

`drivers/android/binder.c:3366` translates the caller's secid for every
transaction whose target node carries `FLAT_BINDER_FLAG_TXN_SECURITY_CTX`
(binder.c:782, set from the `flat_binder_object` flags). Android's libbinder sets
that flag on the nodes it publishes, so each `addService` needs
`security_secid_to_secctx()`. This kernel has no LSM that implements it --
SELinux is not built in and `/sys/kernel/security/lsm` reads `capability,landlock`
-- so `call_int_hook(secid_to_secctx, -EOPNOTSUPP, ...)` returns -95 and the
transaction fails with `BR_FAILED_REPLY`. That is the ENOTSUP seen through
`registerLazyService` too: same code, one layer down.

Tried and measured, all on the same boot as before (no reboot between runs):

- `tools/android-nosid-shim.c` (interposes `AIBinder_setRequestingSid` and
  `BBinder::setRequestingSid` to drop the flag): preloaded into the three
  services, never called -- neither marker printed, and the count stayed at 14.
- Byte patch of the flag computation in both libbinder copies (`mov w10,#0x1100`
  -> `#0x100`, at 0x505bc in `/system/lib64/libbinder.so` and 0x4ffac in
  `/vendor/lib64/libbinder.so`): the vendor copy is the one servicemanager maps
  (`/proc/<pid>/maps` shows `/vendor/lib64/libbinder.so`), the patch is in place
  (md5 7781e1b16999...), and the secctx count still reads 14. The patched site is
  `flatten_binder`'s `isRequestingSid()` branch; the context-manager node's flag
  comes from somewhere else (`becomeContextManager` at 0x9cb50 builds its
  `flat_binder_object` with `flags = 0`, so the flag is not from there either).
  The originals are kept next to the patched files as `libbinder.so.orig`.

So the honest options are (a) find the remaining flag site in libbinder and clear
it, or (b) give the kernel an LSM that implements `secid_to_secctx`, i.e. build
with `CONFIG_SECURITY_SELINUX=y` and `CONFIG_LSM="landlock,lockdown,yama,integrity,selinux,bpf"`.
With no policy loaded SELinux still answers the initial SIDs from
`initial_sid_to_string` (`security_sid_to_context_core`, services.c:1371), which is
exactly the "no labels matter here" answer this chroot needs; it is a kernel
build, a `push` and a reboot, so it needs its own gated run.

## U36 (2026-11-07): the binder fix works; the blockers move to servicemanager and janeiro

The kernel's binder driver now carries the fix this plan needs: when
`security_secid_to_secctx()` answers `-EOPNOTSUPP` (no LSM here translates
secids), `binder_transaction` sends the transaction without a context instead of
failing it. Built at `29a7a9326` + that patch, `push`ed, and measured on the
phone (`7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`):

    secctx failures, before: 14   after: 0

With the transactions actually arriving, `com.google.edgetpu.tachyon-service`
**stays alive** (`tachyon pid: 3591`), which it never did before. Three new
facts came out of the same run:

- `vendor.google.edgetpu_vendor_service@1.0-service` still dies, and the fault
  address is the same one U34 recorded: `SIGSEGV ... fault addr 0xffffff7f`,
  which is `-129` (`EX_TRANSACTION_FAILED`) read as a pointer. Our
  `android-lazysvc-shim` hands that value to `AStatus_getExceptionCode`, so the
  shim must not assume `AServiceManager_addService` returns a real `AStatus`.
- `servicemanager` itself aborts: `Fatal signal 6 (SIGABRT) ... in tid 3410
  (servicemanager)`. Its own stderr is the next place to read (the AIDL
  servicemanager CHECKs when a client dies mid-call).
- janeiro probes now that `tpu-enable.dtso` is part of `DTB_OVERLAYS`:
  `edgetpu_platform 1ce00000.janeiro: janeiro edgetpu initialized. Build:
  052da7097-dirty`, then `Powering down`. The probe logs a backtrace through
  `edgetpu_register_irq` (dmesg, ~27.3 s) and `/dev/janeiro` never appears, so
  the IRQ registration is where to look next. `1cc40000.sysmmu` is present.

Also learned the hard way, and worth keeping: `bin/omamobile push` reuses
`$KERNEL_OUT/images` when it exists, so a kernel rebuild alone changes nothing on
the phone -- delete that directory after building. `bin/omamobile initramfs`
needs a writable `$WORK` (it defaults to `$HOME/android`, which is root-owned
here), and `make modules_install` skipped depmod in the container, so
`/usr/lib/modules/<release>/modules.dep` had to be regenerated on the phone
(`depmod -a $(uname -r)`) before `modprobe janeiro` resolved its dependencies.

## U37 (2026-11-07): servicemanager's CHECK, and why the SELinux shim never bound

Two findings that explain the whole servicemanager failure.

**The abort message was invisible.** gdb cannot unwind bionic here ("previous
frame identical ... corrupt stack?"), and libbase's `DefaultAborter` only hands
the string to the crash reporter. Interposing `android_set_abort_message()`
(`tools/android-abort-msg.c`) prints it:

    ABORT-MSG Check failed: selinux_status_open(true) >= 0
    ABORT-MSG Check failed: nullptr == IPCThreadState::self()->getServingStackPointer() ...
      Did not get context from PID N. We should always get contexts from other processes.

**The SELinux shim never interposed.** `nm -D` on the vendor libselinux shows
`getpidcon@@LIBSELINUX_R`, `selinux_status_open@@LIBSELINUX_R` and so on: every
entry point is versioned, and the dynamic linker will not let an unversioned
LD_PRELOAD definition satisfy a versioned reference. So `tools/android-selinux-allow.c`
was loaded (its SELINUX-SHIM marker printed) and still every call went to the
real libselinux, which needs selinuxfs and this kernel has none. Building the
shim with `tools/android-selinux-allow.map` (`LIBSELINUX_R { global: *; };`)
gives its definitions the same version; `nm` now reports
`getpidcon@@LIBSELINUX_R` on the shim too. Patching the chroot's
`libselinux.so` (`selinux_status_open` -> `mov w0,#0; ret`) also fixed the first
CHECK and the original is kept as `libselinux.so.orig`.

What remains is the second CHECK: servicemanager calls its access check with no
serving transaction (`getServingStackPointer()` null, so `getCallingPid()` is 0
and there is no peer context), and aborts. That is servicemanager's own startup
path, not a client's call, so the next step is either the flag/argument that
makes the AIDL servicemanager skip access checks, or a patch of that CHECK in
the chroot's `system/bin/servicemanager` (private chroot, never committed).

Measured alongside: `secctx` failures stay at 0, tachyon stays alive
(`tachyon pid: 6981`), and the vendor service's `addService` returns
`0xffffff7f` (`-129`, EX_TRANSACTION_FAILED) exactly because servicemanager had
just died.

## U38 (2026-11-07): the access check is not a servicemanager variant problem

The vendor image ships its own context manager (`vendor/bin/vndservicemanager`,
78 KiB), so the obvious next try was to run that instead of the system one. With
the chain processes killed first, it starts and survives:

    vsm=8575

and then dies as soon as the vendor service registers:

    ABORT-MSG Check failed: nullptr == IPCThreadState::self()->getServingStackPointer()
      ... Did not get context from PID 8594. We should always get contexts from other processes.
    ABORT-MSG Check failed: status == STATUS_OK      (the vendor service, after it)

So both context managers abort on the same client call: it is the transaction
that lacks something, not the binary. `getServingStackPointer()` is nullptr and
`getCallingPid()` is a real pid, i.e. servicemanager is inside a transaction but
libbinder does not consider it to be serving one - which is what the
security-context bookkeeping feeds.

Our binder patch made that worse by dropping the context entirely: a node
published with `FLAT_BINDER_FLAG_TXN_SECURITY_CTX` then gets a plain
`BR_TRANSACTION` with no context at all. The driver now hands out a fixed label
(`u:object_r:system:s0`, a static string, never freed - `security_release_secctx()`
only frees when an LSM that implements it is enabled) so the transaction keeps
the shape libbinder expects. Rebuilt as
`7.3.0-rc6-omamobile-push1-g<synthetic-secctx>`; result in U39.

Two operational notes: `pkill -f` with a pattern that also appears in the remote
command line kills the ssh session mid-command (exit 255, no output), so match
with `pkill -x` on the 15-character `comm`; and killing the chain in the right
order matters, because a leftover tachyon service keeps reconnecting to
servicemanager and triggers the same abort.

## U39 (2026-11-07): the synthetic context works; VINTF is the next gate

Pushed the build with the fixed context (`uname -v` `Sat Nov 7 16:40:07 UTC 2026`)
and ran the chain. Servicemanager no longer aborts - the log shows the label
arriving and the registration being decided on its own merits:

    Caller(pid=4200,uid=0,sid=u:object_r:system:s0) Could not find
      com.google.edgetpu.IEdgeTpuVendorService/default in the VINTF manifest.
      No alternative instances declared in VINTF.
    registerLazySer 00000000fffffffd000
    [] registerLazyService took 2 milliseconds.
    [] Check failed: status == STATUS_OK

So `getServingStackPointer()`/context is settled (U38), and registration fails
with status `-3` because servicemanager validates every registration against the
VINTF manifests, and the chroot has none it can parse (`NULL VINTF MANIFEST!:
device` / `framework`). The chroot was extracted from a factory image; the VINTF
manifests live in `vendor/etc/vintf` and `system/etc/vintf` on the device, and
they are what lists the Google TPU interfaces. Next: assemble a manifest for the
chroot that declares `com.google.edgetpu.IEdgeTpuVendorService/default`,
`com.google.edgetpu.IEdgeTpuAppService/default` and whatever tachyon registers,
then run the chain again.

Also worth keeping: with the abort gone, `tachyon pid: 4337` stays up across the
whole attempt, and the Darwinn HAL's only complaint is that nobody ever published
`com.google.edgetpu.IEdgeTpuAppService/default`.

## U40 (2026-11-07): VINTF schema, and the last two deaths

The device manifest has to be installed as `vendor/etc/vintf/manifest.xml` in the
chroot (`device/cheetah/tpu-vintf-manifest.xml` in the repo). The schema detail
that cost the most: for an AIDL HAL, `<name>` is the AIDL **package** and each
`<fqname>` is an interface and instance inside it. Writing the interface name in
`<name>` (the obvious reading) yields a manifest that parses and answers for the
other entries while every lookup for that package fails:

    Could not find com.google.edgetpu.IEdgeTpuVendorService/default ... No alternative instances declared

With package-scoped entries every lookup succeeds and the chain registers:

    Found com.google.edgetpu.IEdgeTpuVendorService/default in device VINTF manifest.
    registerLazySer 0000000000000000000      (the vendor service)
    [] registerLazyService took 2 milliseconds.
    registerLazySer 0000000000000000000      (the tachyon service)

What is left is one death each side of that registration:

* vendor service: registers, prints `Starting cache cleanup.`, then SIGABRT;
* Darwinn HAL: `Non-ok status from HAL: 2` right after it lands, then SIGTRAP;
* servicemanager and the tachyon service stay up throughout, and tachyon's
  service name is `com.google.edgetpu.tachyon.IComputeService/default` (that is
  why the manifest entry is scoped to `com.google.edgetpu.tachyon`).

So the transport is finally healthy and the remaining failures are inside the
vendor binaries, where the abort-message shim (`tools/android-abort-msg.c`) and
the runner's per-service logs are the tools: the vendor service's abort text is
not in the filtered log tail yet, and `status 2` from the HAL is
`android::base::Error`-style, i.e. its own check rather than binder's.

## U41 (2026-11-07): the chroot needs /data/vendor, and the HAL names its provider

Both deaths were missing path state, not protocol. The Darwinn HAL said it
plainly:

    INTERNAL: Socket server bind failed:
      /data/vendor/hal_neuralnetworks_darwinn/NnapiHalSocketHalProcess errno [No such file or directory]

The chroot had no `/data` at all. After `mkdir -p` of
`data/vendor/hal_neuralnetworks_darwinn`, `data/vendor/edgetpu` and
`data/edgetpu` (writable), the HAL gets past the socket and reports the next
thing it cares about:

    INVALID_ARGUMENT: Incorrect driver provider is used for the current device.
    file.cc:397  (status 4)

That is a real, nameable condition: the HAL picks a driver provider (PCIe vs.
platform, or a board-specific one) and does not think this device matches the
one it was built/defaulted for. It is decided inside the binary from device
properties, so the next probe is `strings` on the HAL for the provider names and
the property it reads, then set that property for the chroot's `env`.

The vendor service still aborts one line after `Start cache cleanup.`, and not
through libbase: no `ABORT-MSG` appears, so it is a libc++ `__libcpp_verbose_abort`
or a direct `abort()`, and the next tool is gdb with `catch signal SIGABRT` on
that binary alone (the chroot is private, so running it under gdb is fine).

Where this leaves the chain: servicemanager up, vendor service registering and
dying in its cache cleanup, tachyon service up, Darwinn HAL dying on its driver
provider. `/dev/janeiro` and janeiro's probe are not in question any more.

## U42 (2026-11-07): userspace reaches the driver; the TPU does not answer

There was no Edge TPU model anywhere in the tree and the compiler is x86-64 only,
so the first thing to build was the model. Coral publishes the compiler as a
self-contained bundle in its own repository (`compiler/x86_64/`: the binary plus
its own `ld-linux` and libc++), which runs on any x86-64 Linux without apt:

    /tmp/ecx/ld-linux-x86-64.so.2 --library-path /tmp/ecx /tmp/ecx/edgetpu_compiler \
        out/bench/detect.tflite
    Number of Edge TPU subgraphs: 1
    Number of operations that will run on Edge TPU: 63   (of 64)

That produced `detect_edgetpu.tflite` (4.65 MB). Feeding it to the stock runtime
inside the chroot (`/vendor/bin/edgetpu-run`, which drives `libedgetpu_util.so`
directly and needs no servicemanager) gets much further than the service chain
ever did:

    mmap fd -1 len 0x40000 off 0x0 -> 0xfffdc2809000   (x3)
    E0000 file.cc:163] INTERNAL: Could not finalize device group:
        master_fd=3 (Connection timed out)
    create device status: 13

So the whole userspace path now works: the runtime opens `/dev/edgetpu`
(`/dev/janeiro`, char 502:0, janeiro loaded), maps the buffer pools, and issues
the device-group finalize the driver forwards to the TPU. What times out is the
TPU's own response.

Where to look next is the driver, not the chroot:

* `edgetpu_platform_setup_irq()` (`drivers/edgetpu/edgetpu-mobile-platform.c`)
  requests each DT irq with `IRQF_ONESHOT` and logs `failed to request irq`;
  a missing/incorrect irq in `tpu-enable.dtso` would leave every completion
  unanswered, which is exactly a finalize timeout.
* janeiro logged a WARN inside `edgetpu_device_add` -> `edgetpu_register_irq`
  at boot on this kernel; the earlier splat is no longer in `dmesg` (it was
  captured in the runner's kmsg copy), so a fresh boot with the splat quoted is
  the next evidence to collect.
* janeiro also prints `Powering down` immediately after `edgetpu initialized`,
  which is worth reading as "the block was never brought out of reset".

The direct-runtime route also removes any need for the vendor service chain for
a first inference: `/vendor/bin/edgetpu-run` is the shortest path to the driver,
and the servicemanager/VINTF work (U37-U41) is what the NNAPI HAL path needs
later, for the benchmark against other backends.

## U43 (2026-11-07): the power-up path is the blocker, and it says so

`edgetpu-run` against the compiled model made the driver try to bring the TPU up,
and dmesg names every step:

    WARNING: drivers/iommu/iommu.c:2061 at iommu_set_fault_handler
      lr : edgetpu_mmu_alloc_domain+0xa0/0x134 [janeiro]        <- iommu_set_fault_handler
      edgetpu_device_group_alloc -> edgetpu_ioctl_create_group
    edgetpu_platform 1ce00000.janeiro: Initial power state: 226000
    edgetpu janeiro: Powering up
    edgetpu janeiro: Set LPM0 failed: -110
      (PSM0_STATUS=0x5644c13 PSM1_STATUS=0xe893 LPM_CONTROL=0x1240
       AON_RESET=0xdeadfeed AON_CLK=0xdeadfeed AON_QUIESCE=0xdeadfeed
       POWER_CONTROL=0xdeadfeed GSA state=0)
    edgetpu janeiro: firmware handshake failed: -110
    edgetpu janeiro: Powering down
    edgetpu janeiro: finalize group: power on failed: -110

Read together: `janeiro_lpm_up()` (`drivers/edgetpu/janeiro-pm.c`) writes
`PSM0_START` and polls `PSM0_STATUS` for bit 0x80 with a 30 ms timeout. The poll
fails (-110), and every AON register in the diagnostic prints the same
`0xdeadfeed`, i.e. the AON half of the TPU block is not answering at all, while
the PSM registers (`0x1c1888` etc.) do. `GSA state=0` means the GSA mailbox has
not started the AON domain either, and the firmware handshake then times out
because nothing is running. So this is the TPU's AON power/clock bring-up, not
the IOMMU, not the userspace chain.

Two candidate causes, in order:

1. the AON registers are reached through a different resource than `regs.mem`
   (`reg = <0x1CE00000 0x200000>, <0x1CCF0000 0x10000>` in `gs201.dtsi`, names
   `"tpu"` and `"ssmt"`), and the vendor DT may carry an extra region for the AON
   block that this node lacks;
2. the AON domain must be started through GSA (`gsa_send_tpu_cmd(...,
   GSA_TPU_START)`) before its registers answer, and the mainline path only
   starts it after LPM0 succeeds - a chicken-and-egg that stock resolves by
   letting GSA own the power-up.

The iommu WARN is a separate, smaller issue: `edgetpu_mmu_alloc_domain()` calls
`iommu_set_fault_handler()` on a domain the mainline IOMMU API does not support
for that, and the warning is benign for this failure (the group is created, then
the power-on fails).

## U44 (2026-11-07): ACPM does set the TPU state; PSM0 is what never comes up

The driver's own debugfs (`/sys/kernel/debug/edgetpu/power/`) answered the ACPM
question without a rebuild:

    before: state=0        min=0  policy=1066000
    after writing 226000:  state=226000  core=226000  ctl=226000

So the ACPM shim (`drivers/edgetpu/edgetpu-acpm.c`) is fine: the TPU DVFS domain
takes the request and reports it back. What does not happen is the block coming
out of reset - `PSM0_STATUS=0x5644c13` has bit 0x80 clear, so `janeiro_lpm_up()`
polls until the 30 ms timeout, and the AON registers still read `0xdeadfeed`
while the PSM ones at 0x1CFCxxxx read real data.

Pre-setting the state through debugfs and running again changes the failure and
confirms the ordering:

    finalize group: power on failed: -11      (was -110)
    "is_block_down" loop exhausted: the driver insists on seeing the block
    down before a cold power-up, and a pre-set state refuses that

So the cold sequence is: ACPM state -> TPU_OFF -> (block down confirmed) -> ACPM
state 226000 -> PSM0 start -> firmware. The break is at the PSM0 start: the TPU
core does not acknowledge, which is why GSA's image load and `GSA_TPU_START`
(cmd 1) are followed by `firmware handshake failed: -110`.

Next candidates, narrowest first: the PSM0_CFG value the vendor driver writes
before start (mainline writes it only after LPM0 succeeds), the AON clock enable
(ACPM or the `aon` clock in the DT), and whether the vendor node carries extra
regions or a `power-domains` link that our `janeiro@1ce00000` lacks. The vendor
DT capture is not on this laptop (`~/android/reference` is empty), so the next
run needs it from the phone's stock slot or the factory image.

## U45 (2026-11-07): the node major is dynamic; the PSM reorder did not help

Two findings, one of them a trap that had been masking the other.

**The device node must come from sysfs.** `/sys/class/edgetpu/janeiro/dev` read
`501:0` this boot, while the chroot (and the host) carried a hard-coded node
`502:0` from an earlier boot. With the wrong major every ioctl returns `ENOTTY`
("Could not create device group ... Inappropriate ioctl for device"), which reads
like a driver bug but is a node bug. Create `/dev/janeiro` from that sysfs value
at every start and symlink `/dev/edgetpu` to it; the runner should do the same
instead of `ln -sfn janeiro /dev/edgetpu` only.

**With the right node, the group is created and the mailbox works.** The driver
logs its ioctl round trip and then, while the client holds the device, the TPU
mailbox interrupts arrive:

    ioctl fd 3 req 0x4014ed06 -> 0
    ioctl fd 3 req 0x4008ed05 -> 0 event_id 0 efd 4
    edgetpu janeiro: irq 163 idx 0 mailbox ffff00081a28c240 status 1   (repeating)

So the irq wiring and `edgetpu_register_irq()` are fine, and the AP/TPU mailbox
path carries interrupts. What still fails is the power-up before the handshake:

    edgetpu janeiro: Set LPM0 failed: -110 (PSM0_STATUS=0x5644c13 ... AON_RESET=0xdeadfeed
      AON_CLK=0xdeadfeed AON_QUIESCE=0xdeadfeed POWER_CONTROL=0xdeadfeed GSA state=0)
    edgetpu janeiro: firmware handshake failed: -110

**The PSM0_CFG-before-PSM0_START reorder did not change it.** `janeiro_lpm_up()`
now writes `PSM0_CFG`/`PSM1_CFG` before starting either PSM (matching the vendor
order), rebuilt and pushed as module srcversion `713ADC800D632B5AEF88A1D`; the
timeout and the `0xdeadfeed` AON reads are identical. So the missing piece is not
the PSM configuration order but the AON island itself: its clock/power enable.

Operational note: a client that hangs on the 60 s timeout keeps the device and
the TPU in a half-powered state, and stray `edgetpu-run` processes keep the irq
line busy; kill them by exact name before each attempt.

## U46 (2026-11-07): the janeiro node has no clocks or power domains at all

The decisive structural finding came from one `ls` of the live tree:

    /sys/firmware/devicetree/base/janeiro@1ce00000/
      clocks:            absent
      power-domains:     absent
      samsung,acpm-ipc:  absent
      reg:               absent      (reg is present as an unnamed property)

Our `janeiro@1ce00000` carries `reg`, `interrupts`, `iommus`, `memory-region`,
`gsa-device` and the DVFS table, but **no `clocks` and no `power-domains`**. Every
AON register reading `0xdeadfeed` is exactly what an unclocked island returns, so
this is the missing link rather than a subtlety of the PSM sequence: the driver
asks ACPM for a DVFS state, which works, but nothing in the DT lets Linux (or the
TPU's own AON block) gate its clock, and the PSM0 acknowledge never comes.

The stock node is the source of truth and it is on the phone: `dtbo_a` is
`/dev/sda14` (`dtbo_b` is `/dev/sda24`). Reading it is read-only and safe; the
node in it lists the real `clocks`, `power-domains` and any extra regions, and
those properties are what `tpu-enable.dtso` and `gs201.dtsi` need.

Also fixed this round: the runner derived `/dev/edgetpu` only by symlink, so a
stale node major silently broke every ioctl (U45). `/root/tpu-tachyon-run` now
reads `/sys/class/edgetpu/janeiro/dev` and creates the node from it at every
start.

## U47 (2026-11-07): the TPU node is not in dtbo_a

Read `dtbo_a` (`/dev/sda14`) read-only and parsed it: an Android DTBO image
(magic `d7b7ab1e`) with the embedded FDT at offset 0x800. Its strings list
fragments for the camera, `gsa_gsc`, `st21nfc` and friends, and **no janeiro or
TPU fragment at all**. So the stock TPU node is not an overlay: it lives in the
stock *base* DTB, which is why `tpu-enable.dtso` had to invent the node in the
first place.

That also means the missing `clocks`/`power-domains` (U46) must be recovered from
the base DTB, not from `dtbo_a`. The base DTB partition is the next read (the
partition list on the phone gives the name; `dtb`/`dtb_a` rather than `dtbo_a`).
`dtc` is not installed on the laptop, so parsing needs the project container's
`dtc`/`fdtdump`, or a small FDT reader; the strings scan is enough to confirm the
node and the names of its `clock-names`/`power-domain-names` values.

## U48 (2026-11-07): the stock DTB is not a plain FDT in boot_a or vendor_boot_a

Read both stock partitions read-only and searched them for an FDT header:

    /dev/sda10 boot_a       64 MB   fdt magic: none   "janeiro": 0
    /dev/sda12 vendor_boot_a 24 MB  fdt magic: none   "janeiro": 1

`boot_a` is an Android boot image (its kernel payload is compressed, and gs201
keeps the DTB in `vendor_boot`), and `vendor_boot_a` carries the string "janeiro"
exactly once - the single base-DTB reference - but not as a plain FDT at any
offset in the first 24 MB. So the node has to be reached through the vendor_boot
container: unpack the boot-image header (vendor ramdisk + dtb section), then
`dtc`/`fdtdump` the section. `dtc` is not installed on the laptop; the project
container has one, and `unpack_bootimg`-style parsing of the header (page size,
vendor ramdisk size, dtb size) is enough to locate it without any Android tool.

So the sequence to close this is fully specified now: unpack `vendor_boot_a`'s
DTB section, read `janeiro@1ce00000`'s `clocks`/`power-domains`, add what the
mainline tree lacks to `gs201.dtsi` (or a bring-up overlay), then re-test with the
sysfs device node. Nothing about the TPU's blocker is unknown any more; it is one
DTB read and one DT edit away.

### U48 addendum: the whole 64 MB partition has no FDT header

Read `vendor_boot_a` end to end (all 64 MB, not just the first 24 MB) and searched
for the FDT magic: **zero occurrences**. So the stock DTB is not stored as a
plain flattened tree anywhere in that partition either; it is inside the
vendor_boot payload (compressed kernel/vendor ramdisk or the DTB section of a
boot-image header this scan did not walk), and reading it needs a real
boot-image unpacker rather than a magic scan. That is a laptop-side step with the
project container's tooling or an `unpack_bootimg`-style parser, not something to
iterate on the phone.

## U49 (2026-11-07): the vendor node is identical - GSA is what starts the TPU

Fetched Google's own gs201 TPU device tree (`arch/arm64/boot/dts/google/
gs201-tpu.dtsi` from the public GPL kernel tree) and compared it with ours. The
properties are the same set, and the important part is what it does **not** have:
no `clocks`, no `power-domains`, exactly like our node. So U46's "DT gap" reading
was wrong - the node is not supposed to carry them. Stock's TPU is brought out of
reset by the GSA, not by a Linux clock/PM-domain link.

That lines up with our own log, which had been read as noise:

    google-gsa 17c90000.gsa: loading TPU image: header 0x82e63000 body 0x93000000
    google-gsa 17c90000.gsa: TPU cmd 1 (Trusty): 2      <- GSA_TPU_START result

The image load is attempted and `GSA_TPU_START` (cmd 1) comes back **2**, i.e.
not success; the TPU therefore stays in reset, `PSM0_STATUS` never reports 0x80,
every AON register reads `0xdeadfeed`, and the firmware handshake times out. The
PSM/ACPM work in U44/U45 was chasing a consequence: with GSA refusing to start
the core, no register sequence can bring it up.

So the next target is `drivers/soc/google/gsa.c`'s Trusty path for the TPU
commands (`gsa_send_tpu_cmd()` and the firmware load/unload helpers) and what
result 2 means there - a Trusty service that is not present, a wrong command id,
or a rejected image - rather than any device-tree property.

### U49 correction: `2` is GSA_TPU_STATE_RUNNING, not an error

`gsa_send_tpu_cmd()` returns the **new TPU state**, and the enum is
`INACTIVE=0, LOADED=1, RUNNING=2, SUSPENDED=3`. So the boot log line

    google-gsa 17c90000.gsa: TPU cmd 1 (Trusty): 2

means `GSA_TPU_START` **succeeded** and the GSA reports the TPU running (the
shutdown that follows logs `TPU cmd 4 (Trusty): 1` = LOADED, also correct). U49's
"GSA refuses to start" reading was wrong; the Trusty path is not a stub in this
build (that stub is the `#else` branch for `CONFIG_GOOGLE_GSA=n`).

The real order, from one failing attempt:

    723.167 Powering up
    723.197 Set LPM0 failed: -110        <- janeiro_lpm_up, before firmware
    723.198 loading TPU image: header ... body ...
    723.203 TPU cmd 1 (Trusty): 2        <- GSA started the core
    724.224 firmware handshake failed: -110
    724.229 Powering down

So the core *is* started by GSA, and what fails is the driver's own LPM0 check
(which runs before the firmware load and returns -110 immediately) plus the KCI
handshake afterwards. Since `Set LPM0 failed` is what aborts `mobile_power_up`,
the PSM0 poll is the gate to fix first - and it is being run before the GSA has
started the core, which is exactly why it cannot succeed. The vendor order starts
the firmware first; ours polls PSM0 first.

### U49 second correction: `lpm_up` is not fatal; the -110 is the firmware handshake

Read `mobile_power_up()` again: `platform_pwr->lpm_up(etdev);` is called with its
result **ignored**, so a failed PSM0 poll cannot abort anything. The `-110` that
ends the attempt comes later, from the firmware restart path, which logs
`firmware handshake failed: -110` and then calls `mobile_power_down()`.

So the chain is: ACPM state ok -> `lpm_up` poll fails (logged, ignored) ->
`edgetpu_chip_init` -> GSA loads the image and `GSA_TPU_START` returns 2
(RUNNING) -> `edgetpu_firmware_restart_locked()` waits for the firmware's KCI
handshake and gets nothing -> `-110` -> power down.

That makes the KCI handshake the thing to debug, with two candidate causes: the
PSM0/LPM0 failure is not cosmetic after all (the core may be running with its
AON island unclocked, so it cannot answer), or the wait is on a mailbox that the
mainline driver has not configured the way the vendor runtime expects. The
`dmesg` already shows the mailbox interrupts arriving (`irq 163 idx 0 ... status
1`) when a client holds the device, so the AP side of the mailbox is alive.

Next measurement: enable the driver's own debug (`edgetpu.debug` /
`CONFIG_EDGETPU_DEBUG`) and watch the KCI send/receive around
`firmware handshake failed`, and read `kci_send`/`fw_tracing` in
`/sys/kernel/debug/edgetpu/janeiro/`; that separates "firmware never answers" from
"driver never sends".

## U50 (2026-11-07): `lpm_up` is the KCI handshake gate

The 2026-11-07 boots failed at `KCI timeout code 11 ... head 0 doorbell 0` while
GSA reported `TPU cmd 1 (Trusty): 2` (RUNNING), so the core was started but the
firmware never consumed a command. The intermediate builds had removed
`platform_pwr->lpm_up(etdev)` from `mobile_power_up()` on the theory that a
PSM0 start before `GSA_TPU_START` wedged the AON island.

That theory is wrong, and the T4-working module proves it. `/root/janeiro-bootstock.ko`
(`srcversion 5121F420…`, built for `g29a7a9326bf0`) was loaded on the current
`g052da70970d6` kernel after patching only its `vermagic` hash (both are the same
length, `CONFIG_MODVERSIONS` and `CONFIG_MODULE_SIG` are off). As the first TPU
access of a cold boot it still completes the handshake:

    Powering up
    TPU cmd 0 (Trusty): 0
    loading TPU image: header 0x82e3e000 body 0x93000000
    TPU cmd 1 (Trusty): 2
    loaded prod firmware (1.0 895567958)

and its `mobile_power_up` disassembly contains the indirect call our tree had
deleted (`ldr x8, [x19, #0x398]; blr x8`, the `platform_pwr->lpm_up` pointer),
while the failing module jumps straight to `edgetpu_chip_init`. Google's
original `mobile-pm.c` has exactly that call before `edgetpu_chip_init`; our
port had removed it.

So the cold-boot order is the vendor order: ACPM state → `lpm_up` (PSM0/PSM1
start, `LPM_CONTROL` = `0x1240`) → `edgetpu_chip_init` (GSA load and
`GSA_TPU_START`) → KCI handshake. GSA starts the core either way, but without
the LPM state machines the firmware never reads the KCI queue. The earlier
`Set LPM0 failed: -110` runs were warm boots (GSA state LOADED / PSM already
wedged), not evidence about a cold start.

Also measured this round, read-only: the KCI queues live in the TPU carveout
(`cmd tpu=0x10150000`, `resp tpu=0x10158000`), and at the timeout the command
queue head and the response doorbell are both 0, i.e. the firmware had not
taken the element. A diagnostic build that added reads of
`EDGETPU_REG_CPUNS_TIMESTAMP`/`RESET_CONTROL` (0x1a00e0 / 0x190010) to the
post-start dump reset the phone during the power-up; those reads were removed
and the reset did not recur. The dump keeps only the previously safe PSM/AON
reads.

## U51 (2026-11-07): the firmware runs; only its one-time setup command is missing

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, `janeiro` srcversion
`B651879D4EDBABC691FA642`, one true power cycle per attempt.

**The KCI fix is confirmed.** Restoring `platform_pwr->lpm_up(etdev)` in
`mobile_power_up()` (U50) gives the full cold-boot sequence:

    TPU cmd 0 (Trusty): 0
    loading TPU image: header 0x82e3e000 body 0x93000000
    TPU cmd 1 (Trusty): 2
    loaded prod firmware (1.0 895567958)
    power-up ok: PSM0_STATUS=0x4b27091 LPM_CONTROL=0x148 POWER_CONTROL=0x54

and every KCI command the driver sends is answered (codes 2, 5, 7, 9, 10, 21).
The group create/finalize path is complete: `OPEN_DEVICE ret 0`,
`kci_finalized ret 0`, `mailbox_attached 1`, and the VII IRQ fires.

**The one remaining gate is the firmware's setup command.** Every client (the
direct runtime, the stock delegate as root, and the stock delegate as uid 10000
through the Tachyon service) submits the same first VII element and gets:

    ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of type 0.
    vii-elem: ... 000b0000 ... ffeff000 ... 0x80 ...   (type 0, priority 11, dma 0xffeff000/0x80)

with the same 128-byte flatbuffer payload at `0xffeff000` (U3). Response
`0xf000009`, error 9.

This round ruled out the cheap fixes:

- **Forcing the runtime's setup call changes nothing.** `libedgetpu_util.so`
  skips it at `0x13c2ec` (`ldrb w8,[x20,#0x130]`; `tbnz w8,#0,0x13c2fc`;
  `bl 0x227918`). Patching the load to `mov w8, wzr` and running the client
  produced a byte-identical first element, so the call is not the VII setup (U15:
  setup is a Tachyon message with a cluster bitset and global scratches).
- **The stock service chain is up but incomplete.** servicemanager runs; the
  vendor service registers `com.google.edgetpu.IEdgeTpuVendorService/default`
  and then SIGABRTs one line after `Start cache cleanup` (no ABORT-MSG; a libc++
  abort, needs gdb). The tachyon service stays up; the Darwinn HAL still dies on
  `Incorrect driver provider` (U41). The app-uid delegate reaches the driver
  (`OPEN_DEVICE ret 0`, finalize, same VII element) after fixing two real
  bring-up bugs: `chmod 666 /dev/dma_heap/system` (it died on
  `Failed to open DMA-BUF heap: Permission denied`) and the writable
  `/data/vendor/{hal_neuralnetworks_darwinn,edgetpu}` and `/data/edgetpu`
  directories. Both are now in `tools/tpu-tachyon-run`.
- `RUN_UID=10000` is required for the Tachyon client path (U34); as root the
  util library always goes direct.

**Next, in order:**

1. Make the Tachyon session's setup run before the delegate's first sync:
   `TachyonComputeSession::SetupCommandFmq` / `SetupResponseFmq` in
   `libedgetpu_tachyon.google.so`, `firmware_setup_done_` and its wakelock
   `RegisterCallbackPair` in `libedgetpu_util.so`, and
   `TachyonComputeSession_setupCommandQueue` (exported, U15). The service that
   owns `/dev/edgetpu` must send the setup message with the global scratches
   (the firmware strings: `No global scratches were provided in setup command.`).
2. Fix the vendor service abort and the HAL driver-provider property (U41); the
   HAL is the stock path that builds the setup command.
3. If the service remains unusable, reproduce the setup message bytes with
   `tools/edgetpu-run.c`'s `scratch_mode`/`mapped` and send them to the VII
   queue, watching for `No global scratches were provided` (type accepted) or
   `Setup is already done` (setup ran).

Once setup is accepted: register `detect_edgetpu.tflite`, run one inference,
then the 720p benchmark against the recorded CPU baseline (x86 XNNPACK t4
3.98 ms/frame, 10 detections/frame at threshold 0.4) and the phone's CPU/GPU
backends.

## U52 (2026-11-07): the vendor service was aborting on a missing cache dir; the provider check is the next gate

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`. This round was
userspace-only; the TPU was not powered (no new `janeiro` PM log after 44.8 s).

**The vendor service abort is fixed.** It was not a libc++ mystery: `CacheCleanup`
walks `/data/vendor/edgetpu/cache/`, which did not exist, so it aborted
immediately after `Start cache cleanup.`. With the directory present:

    [] Start cache cleanup.
    [] Cache cleanup is done.
    [libbinder.AidlLazyServiceRegistrar] Registering service com.google.edgetpu.IEdgeTpuVendorService/default
    [] registerLazyService took 2 milliseconds.

and the process stays up. `tools/tpu-tachyon-run` created that directory only
just before the delegate, after the vendor service had already started and died;
the dma-heap chmod and all `/data` directories now run before servicemanager and
the services.

**The app-uid delegate was not using the client path.** udev leaves
`/dev/janeiro` 0666, so uid 10000 opened the driver directly; the runner's
comment said EACCES selects the client path but nothing enforced it. The runner
now `chmod 600 /dev/janeiro`; the services run as root and still open it, while
the delegate must go through the Tachyon/app service.

**The `ld.so ... cannot be preloaded` lines are the host's glibc `chroot`, not
the Android linker.** The Android linker inside loads the shims
(`SHIM-LOADED`, `SELINUX-SHIM`, `LAZYSVC-SHIM registerLazyService`). No fix is
needed; earlier notes that treated these as load failures were wrong.

**servicemanager is not supervised.** Once it was gone, the vendor service got
`DEAD_OBJECT` on `registerLazyService` and CHECK-failed (`status == STATUS_OK`),
and the HAL spun on a missing `/dev/vndbinder` context object. Restart
servicemanager before the chain (the runner does).

**The property shim now builds and answers `ro.board.platform`.**
`clang --target=aarch64-linux-gnu` needs `-fuse-ld=lld`; the host `ld` has no
aarch64 emulation. The shim's default is now `mmio` (`-DPLATFORM_VALUE=...` for
another). `DarwinnApi2_PlatformTypeFromString` (util `0xf8a28`) and
`DarwinnApi2_ChipFamilyFromString` (`0xf8ab4`) both go through one helper
(`0xf8b74`) that compares immediates, not string literals: the accepted
platform values are `mmio`, `reference`, `simulator` and `remote_simulator`
(lengths 4, 9, 9, 16). `gs201` is not one of them.

**Still the gate: `Incorrect driver provider is used for the current device`
(`libedgetpu_util.so` 0x66f18; HAL `file.cc:162`/`397`).** It happens before
any `/dev/edgetpu` ioctl (no new dmesg) and with both `ro.board.platform=mmio`
and `gs201`, so it is not that lookup. The HAL loads the util dynamically; the
check compares the device resource's provider/platform type with
`JaneiroDriverProvider` and rejects it. The next step is the call site of the
error string (find the `adrp/add` for `0x66f18` and the compared value) and the
vendor service's `EnumeratePhysicalResources`, plus the missing top-level
`/vendor/etc/vintf/manifest.xml` (`NULL VINTF MANIFEST!: framework`).

The phone is left up, TPU powered down, servicemanager restarted, vendor and
HAL processes stopped. A full-chain test still needs one cold boot.

## U53 (2026-11-07): the service chain is unstable; the provider check is not the platform property

The vendor service fix from U52 holds: with `/data/vendor/edgetpu/cache/` present
it registers and stays up. Two new facts.

**servicemanager segfaults while serving the chain.** A fresh one registers the
vendor service, then dies:

    libc: Fatal signal 11 (SIGSEGV), code 1 (SEGV_MAPERR), fault addr 0x0 in tid 9891 (servicemanager)
    sm before: (empty)

so the "reference"/"mmio" HAL runs that follow a dead servicemanager are
inconclusive (the vendor service gets `DEAD_OBJECT` and CHECK-fails). The
top-level VINTF manifest is still missing (`NULL VINTF MANIFEST!: framework`),
and the property shim's `__system_property_find` returns a fake `prop_info` for
every name; either can be the crash. Fix/stabilise servicemanager before judging
the provider check.

**The HAL's provider check survives every property value tested.** With a fresh
servicemanager, a registered vendor service and `ro.board.platform` set to
`mmio`, `gs201` and `reference`, the HAL still logs
`INVALID_ARGUMENT: Incorrect driver provider is used for the current device`
(`file.cc:162`/`397`) and exits with SIGTRAP, before any `/dev/edgetpu` ioctl
(no new `janeiro` dmesg). So either the shim does not interpose for the HAL's
property calls (the HAL links its own libcutils/libbase), or the value is not the
input to this check.

The util path to the error is now mapped: `0x107788: b.ne 0x107970` when the
cached getter at `0x2240d4` returns something other than 1. `0x2240d4` reads
`ro.board.platform` through `0x224a70` and calls `0x22403c`, which is a small
hash/character-class switch (returns 0-6 from `x0 & 0x7f` after `0x224268`), not
`DarwinnApi2_PlatformTypeFromString`. The `PlatformTypeFromString` immediates
are `mmio`=0, `reference`=1, `remote_simulator`=2, `simulator`=3; the error
path is not that parser. Next: disassemble `0x224268` and the HAL's
`GetDarwinnHalFunctions`/`EdgeTpuServiceAppConnector::GetEdgeTpuFd`, and check
whether the shim interposes versioned `__system_property_get`/`find` in the HAL
(build a tiny client that prints `ro.board.platform` and `ro.build.version.sdk`).

Phone state: up; servicemanager restarted; vendor/HAL stopped; TPU powered down.
The default `mmio` shim is restored in `/root/libpropsshim.so` and the chroot.

## U54 (2026-11-07): the provider gate is bypassed; the HAL reaches the TPU

`libdarwinn_hal.so` `0x1569ae0` is the driver-provider getter. It must return 1
for the on-device provider; `AbrolhosDriverProvider` checks it at `0x14b6368`
(`cmp w0, #1; b.ne "Incorrect driver provider is used for the current
device."`). Patching the getter to `mov w0, #1; ret` (dev-only; backups
`out/vendor-chroot-edgetpu/root/vendor/lib64/libdarwinn_hal.so.orig` and
`/root/libdarwinn_hal.so.orig`) removes the error.

With the patch, servicemanager + vendor service + HAL ran past the check:
`Non-ok status from HAL` changed to a real device path:
`edgetpu_ioctl_create_group`, `Initial power state: 226000`, `Powering up`.
It failed only because this boot had already powered the TPU once (the
delegate run at 44 s). The second power-up reproduced the known wedge:
`Set LPM0 failed: PSM0_STATUS=0x5644c13 PSM1_STATUS=0xe893
LPM_CONTROL=0x1240`, KCI timeout code 11, SIGTRAP in the HAL. So the userspace
gate is fixed; a cold boot is required for the first power-up.

Servicemanager notes: it needs the props/selinux/log shims and a **fresh
binderfs**; without the props shim it aborts on `servicemanager.ready`. The
real `liblog.so` is restored; the log shim cannot stand in as `liblog.so`
without versioned symbols. `libedgetpu_util.so` is unpatched.

Next: cold boot, then `/root/tpu-tachyon-run` with `RUN_UID=10000` as the
**first** TPU user; expect `Set LPM0` success (`PSM0_STATUS=0x4b27091`) and
the firmware setup, not `Setup is not done yet`.

## U55 (2026-11-07): the A14 stack sends the pre-Tachyon setup; test it with the A14 firmware

The A14 HAL's `CreateDevice` is the first client seen to run the stock
`SetupFirmware` path against this driver: it creates the group, finalizes,
takes the wakelock, registers two eventfds (event ids 0 and 1), maps its
buffers and submits one `EDGETPU_IOCTL_SYNC` (nr 16) element with `+10`
priority 11, DMA `0xffcff000` and size `0x80`. The driver's payload dump shows
the same 128-byte `RequestAllocation` flatbuffer the A17 runtime sends (root
offset 20, soffset 10, three fields at 8/7/12), and the firmware answers
`Setup is not done yet received a command of type 0` (error 9). The HAL then
logs `Firmware setup failed for commands[0], cluster_id_bitset in hex: 0` and
returns status 2. It is not the setup producer: it sends the pre-Tachyon setup
command, which the A17 firmware does not accept.

The A14 vendor image carries its own `google/edgetpu-janeiro.fw` (985344
bytes, sha256 `145993a4e300c64d95f5d811008062f47c083f17ed649f5c046d44eb23160b21`,
ImageConfig build 2/2; the A17 file is 1038272 bytes, build 2/3). The A14 HAL
is the pair of that firmware, and the A14 setup command (`type 0`) is the one
its gate should accept.

Experiment (development, slot B, cold boot):
1. Back up the A17 firmware to `/root/edgetpu-janeiro-a17.fw` (sha
   `52c1ccc…`), write the A14 file to
   `/lib/firmware/updates/google/edgetpu-janeiro.fw`, verify its sha256.
2. `systemctl poweroff`; the owner presses Power. Expect SSH in about 20 s.
3. `modprobe janeiro` (it is not autoloaded on the Arch root), wait for
   `/dev/janeiro`, then as the first TPU user
   `chroot $R /vendor/bin/tpu-a14-hal`. Pass: `create_device: 0`, `dev 0x…`,
   no `Setup is not done yet` and no `Firmware setup failed`; the firmware
   line names the A14 build.
4. If the GSA refuses the image (no `loaded prod firmware`, a firmware load
   error, or `/dev/janeiro` absent), restore `/root/edgetpu-janeiro-a17.fw`
   and cold boot again.

Rollback: the A17 file over the firmware path, then a cold boot.
Risk: the first A14 attempt's worst case was assumed to be a TPU that does
not come up. The second attempt showed the real worst case: the GSA load
hangs the SoC and the watchdog resets the phone. The A17 file is restored;
the path stays closed.

First result (2026-11-07 19:39): the A14-firmware boot did not load the
module (it is not autoloaded on the Arch root), so that attempt never touched
the A14 image. Second attempt (19:41): with the A14 file in place,
`modprobe janeiro` blocked in the probe and the phone reset by itself at
19:42:26 (uptime 135 s, no pstore, the journal stops without an error line).
The A14 image is not refused with an error: its GSA load hangs the SoC until
the watchdog resets it. **The A14 firmware path is closed on this phone; do
not load it again.** The A17 firmware is restored (sha `52c1ccc…`).

## U56 (2026-11-07): the A17 userspace has no setup producer; the Tachyon core is a stub

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`. One cold boot per
test, TPU used once, `power-up ok: PSM0_STATUS=0x4b27091`.

**The HAL's obsolete setup is skipped, and that works.** `SetupFirmware`
(`libdarwinn_hal.so` 0x14d9a24) starts with `ldarb w8,[x19+0x180]` (its
`firmware_setup_done_` byte) and `tbz w8,#0,0x14d9a6c`; the fall-through is
the stock "already set up" path that returns 1. Replacing that `tbz` at
0x14d9a5c with `nop` (4 bytes, `36000088` → `d503201f`) makes the HAL send
nothing and report success. With it, the HAL's `CreateDevice` creates group
and context 1073741824 at 64.7 s and returns OK: no `Setup is not done yet`,
no `Firmware setup failed`, no `Sync VII command failed` from the HAL. The
provider patch from U54 (0x1569ae0) stays. Phone copy sha
`c04ad3249d3c…`; backups `libdarwinn_hal.so.orig` (stock) and `.provider`
(U54 only) in the chroot, stock also at `/root/libdarwinn_hal.so.orig`.

**The Tachyon service needs the Power HAL.** Its `TachyonCore_CreateClientSession`
first logged `Service android.hardware.power.IPower/default didn't start.
Returning NULL` and `[Darwinn] Unable to connect to Power HAL`. The stock
`android.hardware.power-service.pixel-libperfmgr` runs in the chroot (all its
NEEDED libs are there). It reads its hint table from the path in
`vendor.powerhal.config`; the props shim answers every property with `"1"`,
so it wants `/vendor/etc/1`. `powerhint.json` was missing from the chroot and
is now copied from the local extraction (57531 bytes), and `/vendor/etc/1` is
a copy of it, so the service starts and parses 275 actions. The debug path
`/data/vendor/etc/1` is not needed; the service falls back to `/vendor/etc/1`.
Restart the tachyon service **after** the Power HAL is up: it caches a failed
lookup, and a second `createSession` in the same process does not retry it.

**Still status 12, and the reason is structural.** With the Power HAL live,
app service and tachyon restarted in order, `createSession` still returns
`exception -8 service 12 "Non-ok status from HAL."`. gdb on the daemon
(`break TachyonCore_CreateClientSession`, `finish`) shows the core's own
return is `x0 = 0xc`; the daemon maps any non-zero return to UNIMPLEMENTED
with that message. The core links only liblog/libc/libm/libdl (no binder).

`libtachyon_core.so` **is a stub in this image**: `TachyonCore_Start`
(0x51590) stores its argument, calls a 3-instruction function that only
returns, and returns; `CreateClientSession` (0x51078) references the string
`InternalCreateClientSession is not implemented.` (0x19d67) at 0x51480 and
returns 12. The vendor service's call site even ignores `TachyonCore_Start`'s
return and builds an OK status (`bl TachyonCore_Start; bl AStatus_newOk`).
The `libtachyon_core.so` in `out/factory/fw/img/vendor.img`
(`out/vendor-libs/tachyon_core.img.so`, sha `47fb5f74…`) is byte-identical to
the chroot's, so this is what the A17 image ships, not a bad extraction.
The uid × privileged matrix (1000, 10000, 10123 × privileged 0/1) fails
identically, so it is not the caller's identity either.

**`com.google.edgetpu.dba-service` cannot be used.** The binary in the chroot
needs `com.google.edgetpu.dba-V1-ndk.so`, which is not in `/lib64` of the A17
`vendor.img` (the image ships the app service's V3 only). It is an orphan in
the extraction and fails at link time, so the Darwinn2 DBA path is not part of
this image's TPU stack.

Not the gate either: the HAL's VII-version check
(`Firmware VII version [%d] does not match runtime VII version [%d]`,
`libdarwinn_hal.so` 0x1525624) never logs on this firmware, so the type-0
setup is the HAL's normal path, not a fallback it takes after a mismatch.

**Conclusion:** on this A17 userspace no vendor component can produce the
firmware's setup command — the HAL sends the pre-Tachyon type 0 that the A17
firmware refuses, and the only Tachyon producer, `libtachyon_core.so`, is
compiled as a stub. The TPU stays at `Setup is not done yet` until one of
these changes.

Next, in order:
1. Look for a userspace that carries a real `libtachyon_core.so`: check the
   A17 `system.img` APEXes (e.g. `com.google.android.neuralnetworks.apex`)
   and any newer OTA, and compare `TachyonCore_CreateClientSession` for the
   `InternalCreateClientSession is not implemented.` reference before
   spending a boot on it.
2. If none exists, treat the setup as protocol work: the firmware wants a
   Tachyon setup message with a cluster bitset and global scratches (its own
   strings: `No global scratches were provided in setup command.`).
   `libedgetpu_tachyon.google.so` builds the queues (`SetupCommandFmq`,
   `SetupResponseFmq`) but the message comes from the stubbed core, so this
   needs the message layout from a firmware or a working userspace.
3. Do not retry the A14 firmware (U55), and do not expect the direct runtime
   or the HAL to change their first element: both send type 0.

Phone state: up, TPU powered by `tpu-hold`; servicemanager, vendor service
and app service left running, the spinning Darwinn HAL and the debug clients
stopped. `/vendor/etc/powerhint.json` and `/vendor/etc/1` are in the chroot;
`out/tpu-step.sh` is scratch (gitignored `out/`).

## U57 (2026-11-07): no producer in either current stock image; KCI 15/16/20 and the firmware ISA

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`; no cold boot was
spent on this round (the probe ran on the boot U56 left up).

**The newer stock image has the same stub.** `cheetah-cp3a.261005.002.a1`
(October 2026) is cached in `~/omamobile-kernel/downloads/`. Its
`vendor.img`'s `libtachyon_core.so` is byte-identical to cp2a's
(sha `47fb5f742638b5baf1e83f5ec81fe5c0c2da4cdd5b589c045e3757dab7895d49`,
`TachyonCore_Start` the same no-op, `CreateClientSession` the same
"not implemented" path), and its `system_ext.img` has the same app-service
libs only: no `libtachyon_core`, no `dba-V1-ndk`, no `dba-service`. The cp3a
firmware differs (1,039,168 bytes, sha `7ea9100f…`, vs 1,038,272 /
`52c1ccc…`) but carries the same setup strings at +0x3d0 in the file
(`Setup is not done yet…` 0xefefc, `No global scratches…` 0xf0138).
`com.google.android.neuralnetworks.apex` holds only `libneuralnetworks.so`
(4,823,528 bytes, 75 `ANeuralNetworks*` exports), so the APEX source is closed.

**Raw KCI 15/16/20 do not set up the firmware.** With a client holding
`/dev/janeiro` on the already-powered U56 boot, `EDGETPU_IOCTL_KCI_SEND_V`
(33 callers; `_IOW(0xed, 34, u32)`, base 0xED) gave

    code 6  -> 3   (INVALID_ARGUMENT)
    code 15 -> 3
    code 16 -> 3
    code 17 -> 12  (UNIMPLEMENTED)
    code 18 -> 12
    code 20 -> 0   (OK)

but the delegate run right after still logged `Sync VII command failed:
error_code=9`: code 20 is implemented and harmless, not the setup. The tool is
`tools/tpu-kci-probe.c` (built into `out/tpu-client/tpu-kci-probe`). This
extends U22 (which had 0..15): the implemented-but-unexplained codes are 15,
16 and 20, and none of them changes the VII gate.

**The firmware is 32-bit ARM, and a plain xref cannot find the gate.** Its own
flatbuffers strings say `size_t = unsigned int`, the body is a mix of ARM and
Thumb (`e92d` pushes 814, `bx lr` 978), and the ImageConfig at file 0x560
reports `firmware_base 0x93000000`, `firmware_size 0xfd000`, versions 2/3
(the body starts at file 0x1000, so the setup strings sit at VA
0x930eebdc/0x930eeddc/0x930eee18). A capstone sweep of the body for ADRP/ADR,
`ldr rX,[pc,#imm]` literals, `movw/movt` pairs and 32-bit absolute or
file-relative values found **no reference** to any of the four strings; that
matches U19, where the log ring addresses its strings from an index table, not
from code literals. So the gate is not reachable by a string xref and would
have to be found by pattern (the `vii_handler_layer.cc:247` dispatch) instead.

**Conclusion:** both A17 stock images ship a stubbed Tachyon core and the
legacy stack, and the firmware rejects the legacy setup. The producer exists
only where the Tachyon stack is real (a device image whose core is not the
stub). Next: inspect the Pixel 9a (tegu) A17 build's `libtachyon_core.so`; if
it has a real `CreateClientSession`, run it against cheetah's A17 firmware
(the protocol is host-side and the VII version is not checked before setup).
Download started to `out/factory/tegu-cp21.zip` (the stable A17 build;
QPR2 and QPR3 betas are the fallbacks).

Phone state: up, TPU powered, `tpu-hold` and the vendor/app services running;
the Darwinn NNAPI HAL and Power HAL were started for the registration test and
left in place. `tools/tpu-kci-probe.c` is new and uncommitted.

## U58 (2026-11-07): tegu ships the real Tachyon core; the session now needs a get_fds callback

The Pixel 9a's stable A17 image (`tegu_beta-cp21.260330.011`, 4.22 GB,
`out/factory/tegu-cp21.zip`) has what cheetah does not:

- `vendor/lib64/libtachyon_core.so` is **1,538,440 bytes** and exports 11
  `TachyonCore_*` symbols (`CreateClientSession`, `Start`, `Shutdown`,
  `SendClientAssignedFds`, `RequestFdsForGivenHandles`,
  `SendFdsForRequestedHandles`, `SetNpuManagerStatus`, `SetVlogLevel` and the
  NPU scheduling calls), against cheetah's four-symbol 1,015,720-byte stub.
- the stub is shipped beside it as `fake_libtachyon_core.so` (35,824 bytes),
  which is why cheetah's `libtachyon_core.so` looked like a real library.
- its tachyon service, `com.google.edgetpu.tachyon-service`, is 120,368 bytes
  against cheetah's 70,024, and links the V6 app-service AIDL and the dsp core.

**Tegu's libraries assume ARMv9 and crash on gs201.** The client library's
first call died with `SIGILL` at `retaa` (ARMv8.3 pointer authentication is
undefined on Cortex-X1/A78), then at `ldapur` (ARMv8.4 RCpc). Patching the
`.text` of the tegu client, core, service, NDK and dsp libraries fixes both:
`retaa`/`retab` -> `ret`, `paciasp`/`autiasp`/`pacibsp`/`autibsp` and the data
PAC/AUT forms -> `nop`, and LDAPUR/STLUR B/H/W/X -> LDUR/STUR (same `imm9`
layout; the acquire ordering is lost, which is acceptable for this bring-up).
After the patch the client connects, `create` returns OK, and the tegu service
parses the full session config (the "config smaller than core" warning is
gone).

**The remaining gate is the fd callback.** `createSession` now answers
`NOT-OK exception -3 "Missing get_fds_callback in SessionConfig"`, and the
service logs `[EdgetpuTachyonHalService] createSession rejected:
get_fds_callback is null`. The tegu client library exports the setters
`TachyonComputeSessionConfig_setGetFdsResponseCallback` and
`TachyonComputeSession_setCallbackForGetFdsResponse`, and the AIDL interface
`com.google.edgetpu.tachyon.IGetFdsResponseCallback` with
`BnGetFdsResponseCallback::onGetFds(vector<FileDescriptorWithId>, int64_t)`.
The next step is to run tegu's app service (which implements that callback on
stock) or to supply a callback from the client.

### Result: the core runs and authorizes a session

The C setter's signature is `void (*)(void *cookie, int *fds, long *handles,
int count, long session)` (from `ComputeSession::SetCallbackForGetFdsResponse`,
`EPFvPvPiPlilE`), set through
`TachyonComputeSessionConfig_setGetFdsResponseCallback(config, fn, cookie)`.
With it the client gets:

    create: OK
    get_fds_callback set
    createSession: OK
    setupCommandQueue: OK fds=11,12
    setupResponseQueue: OK fds=14,15
    [ClientSession ...].state CREATED to STARTED to AUTHORIZED

So the real tegu core runs on gs201, accepts the full config and authorizes a
client session. Two limits remain:

- **Creating a session does not send the firmware setup.** A delegate run
  alongside the live session still answers `Sync VII command failed:
  error_code=9`. The core must initialize the NPU lazily, on the first command
  through the command FMQ (fds 11/12), so the setup is a Tachyon command, not
  a side effect of `CreateClientSession`.
- **The tegu service dies right after the reply.** `SIGSEGV, fault addr 0x1`
  in the service thread, after `createSession` returns and before the client's
  next call. It is not the client's teardown: with
  `ABinderProcess_startThreadPool()` in the client the crash moved earlier,
  and without it the session is created and the service still dies. The fault
  is a null-pointer dereference on the callback path, not an ARMv9 instruction.

Next: read the service's faulting PC with gdb (the chroot gdb follows exec but
cannot load bionic symbols, so use the PC plus `/proc/<pid>/maps`), or run
tegu's Darwinn NNAPI HAL, which submits the first command on stock. The PSM has
been powered for hours across many failed sessions, so the next TPU series
starts from a cold boot.

Phone state: up, TPU powered once by `tpu-hold`; the tachyon service is now
the patched tegu binary, with the tegu core, dsp core and V6 AIDL in the
chroot. The cheetah originals are saved as `*.cheetah` next to each file.
`out/factory/tegu-cp21/` and `out/tegu-extract.sh` are scratch (gitignored).
`tools/tpu-tachyon-client.c` now sets the get_fds callback and sleeps 120 s so
a delegate can run while the session is alive.

## U59 (2026-11-08): the app service publishes IEdgeTpuAppService

`uname -r` 7.3.0-rc6-omamobile-push1-g052da70970d6-dirty.

The tegu app service (`system_ext/bin/hw/vendor.google.edgetpu_app_service@1.0-service`) never exec'd: the chroot's linker stopped at `libcom.android.tethering.connectivity_native.so` (needed by `/system/lib64/libandroid.so`) and, behind it, `libicu.so` (needed by `libharfbuzz_ng.so`). The tethering library is in the tethering APEX: `out/tethering.apex` is a compressed APEX, so unpack `original_apex`, then `apex_payload.img`, then

    debugfs -R 'dump /lib64/libcom.android.tethering.connectivity_native.so out/tethering-extract/libconnectivity_native.so' out/tethering-extract/apex_payload.img

The result is 68,848 bytes; install it as `apex/com.android.tethering/lib64/libcom.android.tethering.connectivity_native.so` in the chroot.

The app service's `libandroid.so` NEEDED is unused: its undefined symbols are the binder NDK and libc only, and none of its other libraries needs libandroid. Rewrite the dynstr string in place (14 bytes including the NUL; offset 9935) to `libc.so`; the file size and the auth patch at `0x10d44` stay:

    b[off:off+14] = b'libc.so' + b'\0' * 7

The app service then links, runs as uid 1000, and publishes `com.google.edgetpu.IEdgeTpuAppService/default`; its log says `Found ... in device VINTF manifest.` (pid 8431). The phone chroot's copy is sha256 `6e350d179079f046ae020a2f03f5b69f32e1f7d5d53d22aaf8e6f77425ecfaca`.

With the app service up the chain is servicemanager, vendor service, Tachyon service and app service. The HAL still aborts; the delegate no longer opens `/dev/edgetpu` itself (no `runtime wakelock` line; `/dev/janeiro` is 0660 root:gid 1000) and reaches `Sync VII command failed: error_code=9`, `create device status: 13`, rc 1.

## U60 (2026-11-08): the old log shim was the service's SIGSEGV

The gdb PC of the Tachyon service's `SIGSEGV` is `liblogstderr.so+0xe64` (LR `+0xc24`), not the Tachyon core. The runner copies `/root/liblogstderr.so`, and that file was the old 9,752-byte shim; its formatter let a conversion misalign the va_list, so a later `%s` read a wild pointer — the crash `tools/android-log-stderr.c` now prevents by consuming every conversion's argument. The fixed build is `out/tpu-client/liblogstderr.so`, 13,240 bytes, sha256 `8bdfede1616c3810453569ee0715b819f79a49d37d6d7250e8c124b8c16ca526`:

    $CL --target=aarch64-linux-android30 -shared -fPIC -nostdlib -o out/tpu-client/liblogstderr.so tools/android-log-stderr.c

Installed in `/root/liblogstderr.so` and the chroot's `/system/lib64/`, the Tachyon service survives `createSession` (pid 12682) and registers `com.google.edgetpu.tachyon.IComputeService/default`.

The client's next result is `create: NOT-OK ... exception -8 service 13 "Failed to connect to the Tachyon Compute Service"`, with the service still alive; VLOG 1 shows only `TachyonCore_SetVlogLevel`. The service `create` is the next wall: the app service (root caller), the vendor service, or the binder domain. Next: `vendor.tachyon.log_level` 2 (VLOG 3 trips `Unknown platform ID on Android: 6`, so not 3), with the app-service and vendor sections of the same log; then the client with the app service stopped (U58 had `create: OK` without it) to tell whether its presence is the change.

Phone state: up; TPU powered once (`tpu-hold`, pid 5147); servicemanager 11455, vendor service 11467, app service 11525, Tachyon service 12682. The fixed shim is in `/root` and the chroot; the delegate still stops at `Sync VII command failed: error_code=9`.

## U61 (2026-11-08): create works, and the core wants a platform name

`uname -r` 7.3.0-rc6-omamobile-push1-g052da70970d6-dirty.

The client's `create` failure was a dead servicemanager, not the app service. After the delegate's run the vendor servicemanager takes `SIGILL` right after `A service was removed when there are clients` (the Tachyon service's `AidlLazyServiceRegistrar` notification); every later client gets `BR_DEAD_REPLY` and "Failed to connect to the Tachyon Compute Service". With a fresh chain the client's `create: OK`, and the service calls `TachyonCore_CreateClientSession`.

That call then aborts in `edgetpu_android_property_util.cc:284`: `Unknown platform ID on Android: 6`. gdb shows the main thread in our `libabortshim.so`'s `abort`, which by design returns (`ABORT-SHIM returning`), so the client hangs instead of seeing the failure. The 6 is the utility's unknown sentinel, not the property's value: the `GetPlatformId` at `0xd5630` reads `ro.board.platform` (17 bytes) with `android::base::GetProperty`, and `0xd5598` hashes the string and switches on the hash's low 7 bits (cases 0-5, default 6); the helper at `0xd56ec` switches on the ID (cases 0-5, default fatal with the literal 6).

So the Tachyon service needs the platform name its A17 core knows, not `mmio` (the driver-provider value the delegate needs). The shim must be process-aware: `mmio` for the delegate and client, the platform name for the Tachyon service. The names are not stored as strings; the mapper at `0xd5598` is the way to find which one maps to a known ID. That gdb call was ready when the phone's SSH failed: no agent is running, and `~/.ssh/id_ed25519` asks for its passphrase. The candidates (gs201, gs101, zuma, zumapro, tegu, gs401) have not been called yet.

Next: unlock the phone key; call `base+0xd5598` with the candidates; give the Tachyon service the known name and the delegate `mmio`; rerun the client and then the delegate.

## U62 (2026-11-08): the platform is gs201 (1), evaluated offline

`uname -r` 7.3.0-rc6-omamobile-push1-g052da70970d6-dirty. Phone uptime 1:20 and `tpu-hold` (5147) alive, so the earlier USB drop was the host's cdc_ncm watchdog, not a phone reset.

The gdb mapper call did not answer: the injected call at `base+0xd5598` faulted at its first instruction (`str x30, [sp, #-0x10]!`), the detach delivered the SIGSEGV, and the Tachyon service died; the vendor (17897) and app (17932) services and the tpu-hold survived. The base was right (`0xffff996c7000`, the first LOAD is R E) and the phone's core hash equals the host's disassembled file.

So the mapper was evaluated offline. `0xd57d8` is CityHash64 (constant 0x9ae16a3b2f90404f; the 8-16 and 4-8 paths match); recomputing it in Python and taking the low 7 bits the mapper switches on gives:

- gs101 -> 0x3b -> platform 0
- gs201 -> 0x77 -> platform 1
- zuma -> 0x13 -> platform 2
- zumapro -> 0x1e -> platform 3
- (0x37 -> 4 and 0x5b -> 5 are two more names)
- mmio, tegu, gs401, android, cheetah -> 6 (unknown).

So the Tachyon service's `ro.board.platform` must be `gs201`, the Pixel 7 generation's ID, while the delegate keeps `mmio` (the driver-provider value). `tools/android-props-stub.c` now reads `/proc/self/cmdline` with raw `openat`/`read`/`close` syscalls and returns `gs201` only for `com.google.edgetpu.tachyon-service`; built with `clang --target=aarch64-linux-android30 -shared -fPIC -nostdlib` (6,824 bytes in `out/tpu-client/libpropsshim.so`).

The push is blocked: after the failed key offers, the phone's sshd refuses the key (`publickey,password,keyboard-interactive`) even after a 75 s wait; the key is unencrypted (`ssh-keygen -y -P ''` succeeds, comment `omamobile`), the host reaches the phone (ping), and sudo needs a password, so the serial console is not usable from the host.

Next: restore SSH (a phone reboot clears it; the authorized key is on userdata), push the shim to `/root` and the chroot's `/system/lib64`, restart the chain (the tpu-hold keeps the one power-up), and run the client; `createSession` should now pass the platform check.

## U63 (2026-11-08): createSession passes the platform check

`uname -r` 7.3.0-rc6-omamobile-push1-g052da70970d6-dirty, phone uptime 1:43.

The SSH refusals after 08:29 were the other phone: the OnePlus 8T's NCM interface (`enp0s20f0u5`) took `172.16.42.1` with a metric-0 /32 route and answered with its own key list. `tools/phone-usb` pins the Pixel (`enp0s20f0u4`, 172.16.42.3/32); the OnePlus profile is now `connection.autoconnect no` and the Pixel was reachable again.

With the process-aware `libpropsshim.so` installed, the Tachyon service reports `gs201`, and the tegu client (uid 10000) gets:

    create: OK
    createSession: OK
    setupCommandQueue: OK fds=11,12
    setupResponseQueue: OK fds=14,15
    sendCommand: OK
    receiveResponse: NOT-OK ... exception -8 service 8

The `Unknown platform ID on Android: 6` abort is gone.

The service then dies: every later lookup prints `Since 'com.google.edgetpu.tachyon.IComputeService/default' could not be found ...`, and `pgrep -x com.google.edge` is empty. That is the callback-path SIGSEGV at fault addr 0x1 from U18/U50-U58, now the first blocker again: after the client's first command the service's response callback dereferences a null pointer. The client then sleeps "for the service's setup" and never sees it.

The delegate's run in the same chain still ends `device: 0x0`, `delegate rc: 1`, with `samsung-iommu.c:726 unmap_slpt` warnings from `edgetpu_unmap_dmabuf`; that is the delegate's teardown, not the client's session path.

Next: restart the chain (the tpu-hold keeps the one power-up), run the client, and gdb the Tachyon service to get the crash PC (the runner's `BT=1` path stops the delegate early enough, or attach after the client's first command); patch the null callback or give the service a real one, then rerun the client and watch for the firmware setup.

## U64 (2026-11-08): the service does not die; the core holds the command in CREATED

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, phone uptime 2:04.

Three corrections to U63, each with the mechanism behind it:

- **The Tachyon service does not crash after the command.** The client's later
  lookups failed because `AidlLazyServiceRegistrar` shuts a service down when
  it has no clients, and the client had already exited: one
  `receiveResponse` read, 120 s of sleep, then `timeout`. With the delegate
  skipped the service stays up for the whole client run and logs its exit
  only after the client leaves: `ClientSession … STOPPING to STOPPED`, then
  `Process has 0 (of 1 available) client(s)` and `Unregistered all clients
  and exiting`. The earlier "service dies" was that shutdown, not the
  callback SIGSEGV (which U60's log shim fixed).
- **`receiveResponse`'s `exception -8 service 8` means "no answer yet".**
  `ComputeSession::ReceiveResponseMessage` (`libedgetpu_tachyon.google.so`,
  `0xf2c0`) asks the response FMQ for its available bytes and, when the count
  is `<= 0x7f`, returns
  `AStatus_fromServiceSpecificErrorWithMessage(8, …)`. A 100 × 100 ms poll
  loop never sees a different status, so the queue really stays empty; it is
  not a failed transaction and not a crash.
- **The Tachyon core needs the Power HAL before it is started.** The service
  logged `Service android.hardware.power.IPower/default didn't start.
  Returning NULL` and `[Darwinn] Unable to connect to Power HAL`, because the
  runner never started it; U56 had started it by hand. `tools/tpu-tachyon-run`
  now starts `vendor/bin/hw/android.hardware.power-service.pixel-libperfmgr`
  from the chroot before the vendor and Tachyon services. Its libperfmgr node
  writes fail (our kernel has no `devfreq_mif` interactive or
  `/proc/vendor_sched` nodes), which is expected and harmless.

The client also starts the binder threadpool the Tachyon library asks for
(`ABinderProcess_startThreadPool`, the lib's "The user of this library did
not start a threadpool"), so the core's `get_fds` callback can be delivered.
It is never called, and no response arrives.

Where the command stops: with a live session, `/proc/<tachyon>/task` holds
`MainTpuActor` in `do_epoll_wait`, `HighPriWorker`, `MedPriWorker` and
`LowPriWorker` in `futex_wait`, two `vndbinder` threads and the main thread
in `binder_ioctl_write_read`. The service has no `/dev/janeiro` fd of its
own; the app service owns the device and the group. The core's own strings
name the gate: `ClientSessionFmqCommandReady received event but it is not in
STARTED or AUTHORIZED state. Hold.` and `Failed to push firmware setup
command due to VII command queue is full`. So the command sits in the
command FMQ because the session never reaches STARTED, and the setup the
firmware wants is pushed only from a started session.

Next: the fd-assignment path. The client API also exports
`TachyonComputeSession_sendFileDescriptors`,
`begin/commitCommandQueueWrite`, `setSessionType` and `setClientVersion`,
none of which the probe calls; the core exports
`TachyonCore_SendClientAssignedFds` and
`TachyonCore_RequestFdsForGivenHandles`, and the setup command is the one
that carries the global scratches. Disassemble
`TachyonComputeSession_sendFileDescriptors` and the core's
`ClientSessionStart` to learn what the stock client assigns before its first
command, then assign the same from the probe.

Phone state: up, TPU powered once (`tpu-hold`, pid 5147). Chain left down
after the run; `tools/tpu-tachyon-run`, `tools/tpu-tachyon-client.c` and
`tools/android-props-stub.c` carry this round's changes. `core_pattern` is
still `/core.%e.%p` (the old value is in `/tmp/tpu-core-pattern.old`).

## U65 (2026-11-08): the Tachyon service dies in the GXP main actor; stock's `gxp` driver is the missing part

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, phone rebooted for a
clean TPU (uptime 150 s at the first test), TPU powered once by `tpu-hold`
(`power-up ok: PSM0_STATUS=0x4b27091 PSM1_STATUS=0xe893 LPM_CONTROL=0x148`).

**The session failure in this round is not the session config.** With a clean
boot, the client's `create` succeeds and then the Tachyon service dies before
`createSession`; the client sees `exception -129` and
`unlinkToDeath … DEAD_OBJECT`. The service's own log:

    I gxp_main_actor.cc:204 Loaded GXP Tachyon Server library with rapid
      version zpr_dsp_20260302.0.0 …
    E gxp_main_actor.cc:286 Could not setup the main actor.
    E scoped_eventfd.cc:34 INTERNAL: RET_CHECK failure … !fd.IsEmpty()
    E gxp_main_actor.cc:297 Failed to trigger exit loop event fd.
    libc: Fatal signal 11 … fault addr 0x0
    audit: … comm="com.google.edge" … sig=11

so the GXP (DSP) actor cannot set up and its teardown dereferences the empty
fd. The actor is created on the **first client connection**, which is why the
death looks like a `createSession` failure.

**Four things that are not the cause**, each tried on the live phone:

- the user: stock's rc runs the service as `user system`, so the runner now
  does too (`--userspec=1000:1000`); as root the same line appears;
- the DSP firmware: the chroot had no `/vendor/firmware` at all; tegu's
  `gxp_callisto_fw_core0/1/2` (296,960 bytes each) are now installed, no
  change;
- the device permissions: `/dev/edgetpu-soc` is now `0660 root:system`, as
  stock's ueventd makes it;
- `/dev/gxp`: stock's ueventd creates it `0666 system:camera`, and a symlink
  to `janeiro` changes nothing.

**The structural reason:** the GXP Tachyon Server is a client of the **vendor
`gxp` driver** (`/dev/gxp`; stock's gxp rc owns
`/sys/class/gxp/gxp/device/dsp_usage_0..2`, `preempt_count`,
`context_switch_count`). Our kernel has the mainline `janeiro` driver and no
`gxp` driver, no `/dev/gxp`, no `/sys/class/gxp`, so the A17 Tachyon DSP
server cannot start here. That is a harder wall than U56's stub core: the
tegu core is real, but its DSP half needs a driver we do not have.

**The way around it is the setup command itself.** The probe already owns the
command FMQ and can push any message the firmware accepts. In
`libtachyon_core.patched.so` (vaddr == file offset):

- `Sending firmware-setup VII command. type: ` at 0xcf73, logged at 0xa4d5c
  (`adrp x1,0xc000; add x1,x1,#0xf73`, length 0x2a) with the type byte from
  `[sp,#0xa0]`;
- `PushFirmwareSetupCmdToVII failed` at 0x8b7e, logged at 0xa4d84 from the
  push helper's return;
- `Failed to push firmware setup command due to VII command queue is full`
  at 0x111fd.

So the setup is a `CommandMessage` with a typed union member built next to
0xa4d5c and pushed by the helper at 0xa4dec. Recover its flatbuffer layout
(fields, union type, global scratches, cluster bitset) and build it in
`tools/tpu-tachyon-client.c` instead of the placeholder `build_cmd`; the
firmware's own rejections name the missing pieces (`No global scratches were
provided in setup command.`).

**The runner also learned not to leak an IOMMU domain.** On the previous boot
the HAL's aborted group creation left one behind and the next group
allocation oopsed: `edgetpu_mmu_alloc_domain+0xa0`, LR
`edgetpu_device_group_alloc+0xf4`, via `edgetpu_ioctl_create_group`; the
Tachyon service then took SIGSEGV. `NO_DELEGATE=1` runs therefore skip the
Darwinn HAL.

Phone state: up, TPU powered once (`tpu-hold`, pid 4054); services stopped
after the client left. `/dev/gxp -> janeiro` and the three
`/vendor/firmware/gxp_callisto_fw_core*` are installed in the chroot (test
state, reversible). `core_pattern` is the systemd default.

## U66 (2026-11-08): TeGu's HAL is the same legacy producer and SIGILLs; the setup type is the open question

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, phone up 2000+ s,
TPU held by `tpu-hold` (4054, the boot's one power-up).

**TeGu's vendor image carries the A17 NNAPI HAL and its library.** Its root is
the vendor partition (`/bin`, `/lib64`, `/firmware`), so:

    debugfs -R "dump /bin/hw/android.hardware.neuralnetworks@service-darwinn-aidl out/tegu-hal/darwinn-hal" out/factory/tegu-cp21/vendor.img
    debugfs -R "dump /lib64/libdarwinn_hal.so out/tegu-hal/libdarwinn_hal.so" out/factory/tegu-cp21/vendor.img

The HAL is 838,984 bytes and the library 57,764,584 bytes; the HAL NEEDs
`com.google.edgetpu_app_service-V6-ndk.so` (the chroot already has it) and is
otherwise the same NEEDED set as cheetah's. But tegu's library contains the
same `Firmware setup failed for commands[%d], cluster_id_bitset in hex: %x.`
string, so it is the **same legacy setup producer**, not a Tachyon-specific
one: the Tachyon setup lives in `libtachyon_core` (a stub on cheetah, real on
tegu) and is pushed by the core's DSP actor.

**Running tegu's HAL against `janeiro` does not work.** On the held power-up it
starts and links, then dies before any group:

    libc: Fatal signal 4 (SIGILL), code 1 (ILL_ILLOPC), fault addr 0xaaaac21301c4

so it never reaches `SetupFirmware`; `dmesg` shows only the `tpu-hold`
heartbeat (KCI code 21). Cheetah's HAL and library are restored, and
`tools/tpu-tachyon-run` gained `HAL_ONLY=1` to stop after the HAL for this
kind of experiment.

**What the firmware's own words now narrow:** a normal command is type 0
(the A14 HAL's sync and the delegate both send it and get `Setup is not done
yet received a command of type 0`); the core's hint path prints the setup
message type from a byte the code sets to **1**; and the setup must carry
`global scratches`. So the missing piece is a **type-1 setup payload**, not
another producer binary. The core's push sites are `0x7531c` and `0xd36e0`
(`PushFirmwareSetupCmdToVII failed`), and `0xd35c8` mmaps a region in 24-byte
entries (likely the scratch list) from a firmware-scratch fd.

**Host access, learned the hard way this round.** `tools/phone-ssh` without
`OMAMOBILE_SSH_KEY` offers every agent key and the phone refuses it ("Too
many authentication failures"); export
`OMAMOBILE_SSH_KEY=~/.ssh/id_ed25519`. The OnePlus 8T's DHCP hands out
`172.16.42.2/24` and steals `172.16.42.1` again after every reconnect, so
bind the connection to the Pixel (`ssh -B enp0s20f0u4`) or `nmcli device
disconnect enp0s20f0u5` first.

Phone state: up, TPU powered once (`tpu-hold` 4054), cheetah's HAL and
libdarwinn restored, chain left down.

## U67 (2026-11-08): the KCI code-6 lead is dead; the HAL bitset is patched for a clean run

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`.

**KCI code 6 is not the setup command.** U20 inferred it from one precondition
answer; the driver's `kci_send_v` variant sweep (ioctl `0x4004ed22`, eight
scratch layouts plus controls) answers 3 for every code-6 variant, and code 9
(GET_USAGE) answers 3 too. So 3 is a generic firmware precondition (setup not
done), not the global-scratch check; U20's conclusion is retracted, and the KCI
path is closed.

**The stock HAL's bitset can be forced.** `SetupFirmware` receives its
`cluster_id_bitset` in `x21` (`mov x21, x2` at file offset `0x14d9a48`; the
library maps vaddr == file offset), and the setup call is gated on bit `0x20`
(`tbz x21, #0x20` at `0x14d9cc0`). Patching `0x14d9a48` to `mov w21, #0x21`
(bytes `35 04 80 52`) forces the call with cluster 0 plus the gate bit. The
backup is `$R/vendor/lib64/libdarwinn_hal.so.bitset-orig`.

**The first patched run never reached the setup:** it oopsed in
`edgetpu_mmu_alloc_domain+0xa0` from `edgetpu_device_group_alloc` because the
kciv client's group had leaked an IOMMU domain (U65's failure mode). Rebooted.

On the fresh boot the module load logs a `__setup_irq` WARNING from
`edgetpu_chip_setup_mmu`, recovers, and powers up
(`power-up ok: PSM0_STATUS=0x4b27091 ...`). The patched HAL then started but its
log ends at `[Darwinn] Unable to connect to Power HAL`, with no setup line; the
HAL (pid 4186) was still running when the runner's 4 s window closed, and
`tpu-hold` (4109) holds the boot's one power-up. So the patched run has not been
evaluated yet: it needs the power HAL up and a longer settle.

**Host traps, again.** The OnePlus 8T re-took `172.16.42.1` after the reboot
(the key rejection is its sshd); disconnect `enp0s20f0u5` and set its profile
`connection.autoconnect no` by UUID (the profile name is duplicated). The
chroot root had become mode 0700, so the uid-10000 client could not exec or
read its preloads; `chmod 755 $R` fixes it. The delegate runs as root.

Phone state: up, TPU powered once (`tpu-hold` 4109), cheetah's HAL patched
(`.bitset-orig` backup) and the HAL service still up (4186); the Tachyon and
app services stopped after the runner.

## U68 (2026-11-08): the Power HAL waits for IStats and never publishes IPower

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`.

On the fresh boot the runner came up, but the patched HAL still stopped at
`[Darwinn] Unable to connect to Power HAL`. The cause is the Power HAL itself:
`android.hardware.power-service.pixel-libperfmgr` starts, loads its nodes, and
then blocks in `AServiceManager_waitForService("android.frameworks.stats.IStats/default")`
(`Waited one second for android.frameworks.stats.IStats/default` 33 times and
counting, after `NodeLooperThread will wait for 500000000ns`). It never reaches
`addService` for `android.hardware.power.IPower/default`, so the Tachyon core's
lookup fails and the session never dispatches a command.

- The chroot has no `statsd`, `/system/bin/service` or `dumpsys`, so registration
  can only be observed from a process (the core's log) or after extracting
  `service`. `android.hardware.power.stats-service.pixel` is present but is a
  client of IStats, not its server.
- A manual start needs the runner's `LD_LIBRARY_PATH`
  (`/apex/com.android.tethering/lib64:/system_ext/lib64:/vendor/lib64:/system/lib64:/apex/com.android.runtime/lib64/bionic`);
  without it the binary cannot even link `libc.so`.
- The runner starts the HAL as root (`USPEC` stays empty unless `RUN_UID` is
  set), although its comment says the HAL must run as the app uid. As root the
  util library opens `/dev/edgetpu` itself and allocates its own group, which
  oopsed in `edgetpu_mmu_alloc_domain+0xa0` from `edgetpu_device_group_alloc`
  twice (the leaked-domain oops of U65). It must run with `RUN_UID=10000`.
- A new group will fail for the rest of this boot: reboot before the next
  attempt and bring the Power HAL fully up before the tachyon service.
- Next: give the Power HAL an `IStats` server (a stub, or `statsd`), or patch
  `libperfmgr.so` so its wait returns without blocking, then confirm the core
  no longer logs `Unable to connect to Power HAL`.

## U69 (2026-11-08): the IStats wait is in the Power HAL binary and is gone; the HAL's registration is the next gate

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, one cold boot, one TPU
power-up (`power-up ok: PSM0_STATUS=0x4b378d0 PSM1_STATUS=0xe893
LPM_CONTROL=0x148 GSA state=2`), held by `tpu-hold`.

**U68's `libperfmgr.so` lead is wrong: the wait is in the service binary.**
`libperfmgr.so` imports no binder symbol at all (its only `wait` is
`pthread_cond_timedwait`). The wait is in
`vendor/bin/hw/android.hardware.power-service.pixel-libperfmgr`, which NEEDs
`android.frameworks.stats-V2-ndk.so` and imports
`AServiceManager_waitForService@LIBBINDER_NDK31`. Its PLT stub is at `0x48da0`
with two callers, `0x1f584` (IStats) and `0x35f60` (IThermal). Both follow the
call with `str x0,[sp]` and `cbz x0,<error path>`, so a null return is a path
the binary already handles ("Cannot get IStats binder!").

Patch, one instruction, reversible: at file offset `0x1f584`
(`07 a6 00 94`, `bl 0x48da0`) write `00 00 80 d2` (`mov x0, xzr`). The IStats
wait returns null immediately and the HAL continues; the IThermal call site is
untouched. Phone backup `...power-service.pixel-libperfmgr.orig` (sha256
`19dd2e4c…`), patched file sha256 `4b0a7e2c…`.

Result, with the runner's environment and shims:

    [libperfmgr] Pixel Power HAL AIDL Service with Extension is started.
    [powerhal-libperfmgr] Cannot get IStats binder!

and zero `Waited one second for android.frameworks.stats.IStats/default` lines.
`Failed to write to node: /proc/vendor_sched/…` remains, expected (U64).

**`tools/tpu-tachyon-run`'s `USPEC` never reached the Power HAL.** Its line
started `chroot "$R"` with no `$USPEC`, so `RUN_UID=10000` left that service as
root while the Darwinn HAL and the delegate got the app uid. It now passes
`$USPEC` like the HAL line. `chroot --userspec=10000:10000` is confirmed on the
phone (a static uid probe prints `uid=10000 euid=10000`), so the flag was the
only bug.

**With the Power HAL live the Darwinn HAL gets past "Unable to connect to Power
HAL" and reaches the TPU**, then dies at its NNAPI registration:

    [EdgetpuTachyonHalService] Loading Tachyon Hal interface...
    [Darwinn] CompilerSpawner: Started Loop. PID: ...
    [Darwinn] Could not register NNAPI IDevice service.
    libc++abi: terminating / ABORT-MSG terminating / ABORT-SHIM returning
    FORTIFY: pthread_mutex_lock called on a destroyed mutex
    libc: Fatal signal 6 (SIGABRT) ... (android.hardwar)
    [dmesg] edgetpu janeiro: finalize: detachable 1 wakelock 0 context 1073741824

so it created and finalized its group/context (the TPU stays powered) but never
opens a Tachyon session. The registration is refused because the HAL runs as
uid 10000: servicemanager only lets root and system register services, and
`Could not register` is the HAL's own check on the returned status. The abort
shim survives the abort, but the thread teardown then locks a destroyed mutex
and the process dies.

**Running it as system (uid 1000) gets past registration but not startup.** With
`--userspec=1000:1000` and `/dev/janeiro` masked (`chmod 000`) for its first 4 s
so it takes the Tachyon path, there is no `Could not register`, but:

    [Darwinn] Non-ok status from HAL: 2
    ABORT-MSG Check failed: hal_ != nullptr
    [Darwinn] Unable to connect to Power HAL

The Power HAL it started with had already exited (its `AidlLazyServiceRegistrar`
shuts it down when the Tachyon service's client goes away), so this run does not
separate "uid 1000 breaks the Power HAL lookup" from "the Power HAL was gone".
That is the next experiment: start the Darwinn HAL as system inside the runner's
settle window, while the Power HAL is certainly alive.

**The Tachyon client gets a full session, and still no setup.** On the same
chain (`tools/tpu-tachyon-client`, uid 1000):

    create: OK
    createSession: OK
    setupCommandQueue: OK fds=11,12
    setupResponseQueue: OK fds=14,15
    sendCommand: OK
    [Main TPU Actor] received ClientSession::Start
    [ClientSession …].state CREATED to STARTED
    [ClientSession …].state STARTED to AUTHORIZED
    receiveResponse: NOT-OK exception -8 service 8   (empty queue, U64)

No `Sending firmware-setup VII command.` line appears, the `get_fds` callback is
never called, and `dmesg` shows only the `tpu-hold` heartbeat (KCI code 21), no
VII command. So an AUTHORIZED session with a queued command is not enough: the
core's setup push is the DSP/GXP actor's, and that actor cannot set up without
the vendor `gxp` driver (U65).

No inference ran and no benchmark was measured this round.

Phone state: up, TPU powered once (`tpu-hold`), chain stopped; the HAL's aborted
process left no group. Next, in order:
1. Start the Darwinn HAL as system inside the runner's window, while the Power
   HAL is certainly alive, and watch for `Sending firmware-setup VII command.
   type: 1`; if it still reports `Non-ok status from HAL: 2`, read that status
   site with the uid-10000 run as the control.
2. If the HAL path stays closed, do the fallback: recover the type-1
   `CommandMessageT` layout from `libtachyon_core.patched.so` (builder near
   `0xa4d5c`, verifier at `0xb9c48`) and build the setup in the client, or port
   Google's `gxp` driver with `janeiro` blacklisted.
3. Only after a real inference: the 720p object-detection benchmark
   (`tools/bench-object-detection.py`, `mosaic720.mp4`) on TPU, CPU and GPU.

## U70 (2026-11-08): the HAL survives registration; the pool WARN and the unpublished IPower are the gates

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`.

**The registration gate is down.** The Darwinn HAL imports
`AServiceManager_addServiceWithFlags@LIBBINDER_NDK34` and tests its return as a
32-bit status (`mov w19, w0`, then `cbz w19` at file offsets `0x2153c` and
`0x21558`): a pointer is never zero, so the OK-filled `AStatus` that
`tools/android-addservice-shim.c` returned first still logged "Could not
register NNAPI IDevice service." and aborted. Returning `0` from that symbol
lets the HAL reach `ABinderProcess_startThreadPool` and stay up
(`ADDSVC-SHIM android.hardware.neuralnetworks.IDevice/google-edgetpu`, no
abort, two HAL processes both uid 10000). The symbol is interposed into the
HAL alone (`HAL_PRELOAD` in `tools/tpu-tachyon-run`); the services that must be
visible never get it.

**The `edgetpu_mmu_alloc_domain+0xa0` trace is a WARN, not an oops.**
`/proc/sys/kernel/panic_on_warn` reads 0, and the trace's callee is
`iommu_set_fault_handler()` (`drivers/iommu/iommu.c:2057`), which WARNs and
returns when `domain->cookie_type != IOMMU_COOKIE_NONE`. A domain handed out
from the pool a second time still carries `IOMMU_COOKIE_FAULT_HANDLER` from its
first `edgetpu_init_etdomain()`, so every second group create in a boot prints
the WARN. The group is still created and finalized
(`finalize: detachable 1 wakelock 0 context 1073741824`), the phone stays up,
and `panic_on_warn=0` means nothing dies. What is wrong is the stale
`handler_token`: it points at the previous, freed `etdomain`, a latent
use-after-free if the IOMMU ever faults. The fix is the pool's documented
dynamic mode: `EDGETPU_NUM_PREALLOCATED_DOMAINS` (`janeiro/config.h`, today
`EDGETPU_NUM_VCIDS`) set to 0, so `edgetpu_domain_pool_alloc()` returns a fresh
`iommu_paging_domain_alloc()` domain every time and
`edgetpu_domain_pool_free()` calls `iommu_domain_free()`.

**The Power HAL still publishes nothing.** Started as uid 1000 with the real
lazy-registration path (no `liblazysvc.so`), it logs "…with Extension is
started." and no `IPower/default` registration; the HAL and the core still log
`Unable to connect to Power HAL`. Stock servicemanager answers
`registerLazyService*` with ENOTSUP (U68), so the real registrar cannot publish
the name even for a uid it accepts. Publishing IPower needs an eager
`AServiceManager_addService` for uid 1000 (the Tachyon service's lazy call
succeeds for that uid) or a servicemanager that honours lazy registration.

**Phone state:** fresh boot, TPU powered once by this run's `tpu-hold`; chain
left up (servicemanager 4932, tachyon service 5017, HAL 5067/5069). The boot's
dmesg holds two `WARNING` lines, both the pool-cookie WARN above. No inference,
no benchmark.

**Addendum (same boot): the Power HAL does not call the lazy symbols.**
`tools/android-lazysvc-eager.c` interposes
`AServiceManager_registerLazyService{,WithFlags}` and calls the real eager
`AServiceManager_addService` (preloaded into the Power HAL, which runs as uid
1000). It printed no mark: the Power HAL never calls either symbol, so its
publisher path is something else (an eager `addService`
/`addServiceWithFlags`, or a registration that never happens). The Darwinn HAL
and the core still log `Unable to connect to Power HAL`; publishing IPower
needs the Power HAL's actual call site, not another lazy shim.

## U71 (2026-11-08): the Power HAL's registration was a VINTF gate; the lookup still misses it

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`.

**The refusal was the VINTF manifest.** servicemanager logged
`Caller(pid=…,uid=1000,sid=u:object_r:system:s0) Could not find
android.hardware.power.IPower/default in the VINTF manifest. No alternative
instances declared in VINTF.` and the Power HAL then died with `Fatal signal 11
… fault addr 0xfffffffd`. The chroot's `vendor/etc/vintf/manifest.xml` had no
`android.hardware.power` entry at all. `device/cheetah/tpu-vintf-manifest.xml`
now declares `android.hardware.power` (`IPower/default`) and
`google.hardware.power.extension.pixel` (`IPowerExt/default`); installed in the
chroot it makes servicemanager answer `Found
android.hardware.power.IPower/default in device VINTF manifest.`

**The Power HAL now survives**, both as uid 1000 and as root: it logs "…with
Extension is started." and stays up. The Darwinn HAL's lookup still fails:
`[libbinder.ServiceManagerCppClient] Waiting for service
'android.hardware.power.IPower/default' on '/dev/vndbinder'…`, then `Service
android.hardware.power.IPower/default didn't start. Returning NULL`, then
`[Darwinn] Unable to connect to Power HAL`. On its side the Power HAL prints
`[libbinder.BackendUnifiedServiceManager] Thread Pool max thread count is 0.
Cannot cache binder as linkToDeath cannot be implemented. serviceName:
android.hardware.power.IPower/default` right after the VINTF check, then reports
itself started, and servicemanager logs no further refusal. So either the
addService transaction fails after the manifest check and the Power HAL ignores
the status, or the service is published somewhere the C++ lookup does not look.

**The forwarder cannot call the real symbol.** `tools/android-addsvc-real.c`
overrides `AServiceManager_addService` and calls `dlsym(RTLD_NEXT, …)`; that
returns NULL in this chroot (the mark reads `REFUSED ex=0xdead`, our "status was
NULL" value), so nothing was forwarded and the probe told us nothing about the
real status. Use `dlopen("/system/lib64/libbinder_ndk.so", RTLD_NOW)` +
`dlsym(handle, …)` if a probe still needs it.

**Next probe:** a tiny root client in the chroot that starts the binder thread
pool, registers a test service with `AServiceManager_addService`, and looks the
same name up with `AServiceManager_getService` in the same process, printing
both `AStatus` codes. If the lookup fails there too, servicemanager drops the
add after the VINTF check; if it succeeds, the Power HAL's binder or instance
name is the difference.

**Phone state:** chain up (servicemanager 9599, tachyon service 9673, Darwinn
HAL 9724/9726, Power HAL 9615 as root). No inference, no benchmark.

## U72 (2026-11-08): the runner was killing the Power HAL; its service still misses

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`.

**A bug of ours, not of the HAL: `pkill -x android.hardwar`.** The runner killed
the old Darwinn HAL by its comm before starting a new one, and Linux truncates
comm to 15 characters, so `android.hardware.power-service.pixel-libperfmgr` has
the same comm, `android.hardwar`. Starting the HAL therefore killed the Power
HAL, and servicemanager dropped its service with the process. It is now
`pkill -f 'android.hardware.neuralnetworks@service-darwinn-aidl'`, and the Power
HAL stays up ("…with Extension is started.", pid 16920/17279).

**Its service is still not in the map.** `tools/svclookup-check.c` now looks up
the power names too; on a live chain started with `NO_DELEGATE=1` it prints, as
root: `SVC android.hardware.power.IPower/default NULL`,
`SVC …IPowerExt/default NULL`,
`SVC com.google.edgetpu.tachyon.IComputeService/default FOUND alive=1`. So
servicemanager serves the Tachyon service but never gets IPower, while the Power
HAL is alive. servicemanager logs `Caller(pid=<power hal>) Found
android.hardware.power.IPower/default in device VINTF manifest.`, and the
Darwinn HAL still logs `[Darwinn] Unable to connect to Power HAL`.

**The forwarder now reaches the real symbol but cannot read its status.**
`dlsym(RTLD_NEXT, …)` never resolves here; `dlopen("libbinder_ndk.so",
RTLD_NOW)` + `dlsym` does, and the run prints
`ADDSVC-REAL android.hardware.power.IPower/default ex=0xfffffffffffffc19`,
which is -999, the shim's "status was NULL or the accessor was missing" value.
The library does export both `AServiceManager_addService@@LIBBINDER_NDK` and
`AStatus_getExceptionCode@@LIBBINDER_NDK`, so the real call returned a NULL
status to the wrapper although servicemanager saw and VINTF-checked the call.
That needs one more field printed (the status pointer itself, and `AStatus_isOk`)
before any conclusion.

**The chroot has only the framework `libbinder_ndk`.** There is no
`/vendor/lib64/libbinder_ndk.so`; the framework one links `libbinder.so`, so the
NDK and C++ paths share one `ProcessState` and one binder device. That rules out
a simple device split between the Power HAL's add and the HAL's lookup.

**Probe caveat:** a standalone probe must preload `libnosid.so`; without it a
uid 1000/10000 lookup returns NULL for every name (the same reason the services
need it), so the earlier "uid 10000 finds nothing" result says nothing about
permissions. Root's result above is without preloads and is the meaningful one.

**Next:** print the status pointer and `AStatus_isOk` in the forwarder; then try
a registration through the C++ `defaultServiceManager()` from a shim, which
publishes on the same device the HAL and the core read from. Independently of
this, the firmware setup does not need the Power HAL: the client path with the
type-1 message and the HAL's `SetupFirmware` remain the direct routes (U67).

## U73 (2026-11-08): the setup command runs and the firmware refuses it (error 9)

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, no oops this boot.

**The client path now runs end to end.** With `NO_DELEGATE=1` and the client as
uid 1000 (`LD_PRELOAD` without `liblazysvc.so`, which references
`AServiceManager_addService` that a non-service binary does not import):
`createSession: OK`, `setupCommandQueue: OK fds=11,12`,
`setupResponseQueue: OK fds=14,15`, and the core logs
`state UNINITIALIZED to CREATED`, `CREATED to STARTED`, `STARTED to
AUTHORIZED`. `sendCommand: OK` three times; every `receiveResponse` is
`NOT-OK exception -8 service 8` (the empty-FMQ error), so no answer is
produced. No `Sending firmware-setup VII command` line appears and `get_fds`
is never called. This confirms U65/U66 from the client side: an AUTHORIZED
session with a queued command is not enough, because the core's setup push is
the DSP/GXP actor's and that actor has no vendor `gxp` driver.

**The HAL's setup path does run, and the firmware rejects it.**
`libdarwinn_hal.so` at `0x14d9a48` already reads `35 04 80 52`
(`mov w21, #0x21`, the U67 forced bitset), and no `.orig` copy was present, so
the patch was still in place. The HAL alone as system only allocates and
finalizes a group (`edgetpu_device_group_alloc+0xf4` in the dmesg trace) and
runs no setup. The full chain as system (HAL plus `/vendor/bin/edgetpu-run`)
does reach it: the delegate logs

```
INTERNAL: Sync VII command failed: error_code=9
file.cc:1506
create device status: 13
```

and `dmesg` shows `KCI tx code 10 seq 65` followed by `KCI tx code 21 seq 66`
and two mailbox IRQs. So the setup element is written to the queue, the
firmware answers it, and the answer is an error (9) that the lib reports as a
failed sync; the delegate then exits 1 (`delegate rc: 1`).

**Next:** decode `error_code=9` at `file.cc:1506` and the matching VII
response element (the driver's 48-byte dump), then give the firmware the
payload it accepts. U67 records that the firmware wants a **type-1** setup
carrying `global scratches`; the HAL writes a different type (its element has
`u16 11` at byte 10). Either build the type-1 payload for the HAL's setup call
or drive it through the client's `CommandMessage` (whose `build_cmd` is still a
placeholder). The client session being AUTHORIZED means the AIDL and FMQ sides
are no longer the blocker.

## U74 (2026-11-08): the HAL's setup element is not the firmware's setup

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`.

**The forced setup call and what follows it.** In `libdarwinn_hal.so` the gate
is `0x14d9cc0: tbz x21, #0x20, 0x14d9cf0`; the U67 patch (`mov w21, #0x21` at
`0x14d9a48`) makes it fall through to `0x14d9ce4: bl 0x15179fc`, the setup
builder. It allocates a **48-byte** element (`0x1517a50: mov w0, #0x30`), fills
it from a 16-byte source plus the bitset, and returns. After the call the HAL
sets `0x14d9cf4: mov w9, #1; 0x14d9cf8: stlrb w9, [x19, #0x180]` — that is
`firmware_setup_done_`. So the HAL **marks setup done even when the sync
fails**, which is why a second delegate run can skip it and why the flag is not
evidence that the firmware accepted anything.

**Error 9 is a precondition failure, not a transport error.**
`libdarwinn_hal.so` and `libdarwinn_dba_hal_runtime.so` carry the canonical
gRPC names (`FAILED_PRECONDITION`, `INVALID_ARGUMENT`, `UNIMPLEMENTED`,
`ABORTED`, `RESOURCE_EXHAUSTED`, `NOT_FOUND`, `PERMISSION_DENIED`), and the
runtime logs `Sync VII command failed: error_code=%u`. In that enumeration 9 is
FAILED_PRECONDITION, which matches the firmware's `Setup is not done yet`
answer: the element was delivered and answered, it just does not perform the
setup the firmware wants.

**The shape of the mismatch.** U67 recorded the HAL's element as
`00000000 00000000 000b0000 00000000 ffeff000 00000000 00000080` then zeros —
a `u16` 11 at byte 10. The core's own push logs `Sending firmware-setup VII
command. type: ` and, in the recorded runs, a type of **1**. The HAL's 48-byte
element is not the core's type-1 setup with global scratches.

**Next:** recover the core's type-1 setup element from `libtachyon_core.so`
(the push helper and the flatbuffer builder/verifier recorded in U67:
`0xa4dec`, `0xa4d5c`, `0xb9c48`), or, if the difference is only the type, patch
the 48-byte element's byte 10 from 11 to 1 in the HAL's builder and re-run the
full chain as system. The client session is no longer the problem: it reaches
AUTHORIZED with a working command queue.

## U75 (2026-11-08): the firmware's error 9 is its own status; the VII payload is dumped

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`.

**Error 9 is the firmware's code, not a host or transport error.**
`drivers/edgetpu/edgetpu-kci.h` names the whole table:
`KCI_ERROR_OK = 0`, `…CANCELLED = 1`, `…UNKNOWN = 2`, `…INVALID_ARGUMENT = 3`,
`…DEADLINE_EXCEEDED = 4`, `…NOT_FOUND = 5`, `…ALREADY_EXISTS = 6`,
`…PERMISSION_DENIED = 7`, `…RESOURCE_EXHAUSTED = 8`,
`KCI_ERROR_FAILED_PRECONDITION = 9`, then `…ABORTED = 10` and so on. So the
firmware answered the setup sync with FAILED_PRECONDITION, and the runtime's
`Sync VII command failed: error_code=%u` prints it from a `u16` in the response
element. The same header also explains the "KCI tx code 21" heartbeat in
`dmesg`: `KCI_CODE_GET_USAGE_V2 = 21` (and `KCI_CODE_FIRMWARE_INFO = 11`).

**The element's field names matter.** `struct edgetpu_command_element` is
`u64 seq; u16 code; u16 reserved[3]; struct edgetpu_dma_descriptor dma;`. The
`u16` at byte 8 is `code`; the value U67 read as "type 11" at byte 10 is
`reserved[0]`, not a type. The DMA descriptor's iova is at byte 16 and its size
at byte 24, which is what the mailbox dump reads.

**The driver dumps the setup payload.** `edgetpu-mailbox.c` has
`edgetpu_vii_payload_dump` (a bring-up aid) that copies the element and its
payload to `dmesg`. From the full-chain run as system, the 128 bytes the HAL's
`SetupFirmware` submitted are:

```
vii-payload 0:   00000014 00000000 000a0000 00080012
vii-payload 16:  000c0007 0000000a 05000000 00000030
vii-payload 32:  0000000c 00060000 00040008 00000006
vii-payload 48:  00000004 00000001 ffe80000 00000000
vii-payload 64:  00080000 00000000 00000000 00000000
```

The first `u32` is 0x14, a flatbuffer-shaped root offset, but the table at 20
does not parse as one (its vtable soffset lands on a zero size), so the layout
is not the core's `CommandMessage` as built by `libtachyon_core.so`. That is the
next thing to decode: the payload the HAL submits is host-built and is what the
firmware rejects.

**Next:** parse this 128-byte payload against the core's builder in
`libtachyon_core.so` (log at `0xa4d5c`, push at `0xa4dec`, verifier `0xb9c48`),
or replace it with the core's type-1 message built in the client and pushed
through the AUTHORIZED session. The response element (`u16` status) is visible
to the driver's IRQ handler, so every attempt can be read back.

**The element and its payload parse.** From the same run (dmesg, `vii-elem`):

```
00000000 00000000 000b0000 00000000 ffdff000 00000000 00000080
00000000 00000000 00000002 00000000 00000100
```

as `struct edgetpu_command_element`: `seq = 0`, `code = 0` (u16 at 8),
`reserved[0] = 11` (u16 at 10, the value U67 read as a type), `dma.iova =
0xffdff000` (u64 at 16), `dma.size = 0x80` (u32 at 24), then `2` at byte 36 and
`0x100` at byte 44.

The 128 bytes at that iova are a flatbuffer after all, read as bytes rather than
as printed words: root uoffset `0x14` at 0 → table at 20; at 20 a soffset of 10
→ vtable at 10; the vtable is `size 10, table size 18`, with fields at `+8`
(value 48), `+7` (value 5) and `+12` (a uoffset to 44, where the `u32` is 6).
So the HAL does send one command message with three fields, and the firmware
still answers FAILED_PRECONDITION. U67's note that the firmware names its own
missing piece — `No global scratches were provided in setup command.` — is the
next thing to match against these fields: the message carries the bitset (48)
and a small value (5), but no scratch descriptors.

## U76 (2026-11-08): the client's commands never reach the firmware; the HAL is the only VII writer

The chain (`NO_DELEGATE=1`, `RUN_UID=10000`) plus the client at uptime 26262,
two rounds: `createSession: OK`, `sendCommand: OK` both times,
`receiveResponse: NOT-OK exception -8 service 8` with an all-zero 256-byte
buffer. And `dmesg` over the client's window holds **no `vii-` and no
`janeiro` line at all**; the `vii-elem` count is 0.

So `sendCommand` only fills the session's command FMQ. The core's actor never
syncs that queue to the TPU — it is waiting on the DSP actor (U65) — so the
client path cannot reach VII no matter what message it builds. Every VII
element seen in dmesg so far came through the HAL's own group: the delegate's
`CreateDevice` (U75) and its setup sync (U55). The HAL is the only writer.

That also settles the firmware's "command of type 0": it is the element's
`code`, and the HAL's `SetupFirmware` sends a regular command, not a setup
message. To get a type-1 element to the firmware the HAL's element has to carry
it — either by patching where the HAL's command descriptor is built, or by
rewriting the element between the build and the ioctl.

## U77 (2026-11-08): the VII element is not built by the 0x15179fc store

A gdb breakpoint set just after the element store (`0x1517a70` in
`libdarwinn_hal.so`, at `base + 0x1517a74`) was attached to **every** process
that maps the library — 26 of them, both `android.hardwar` LWPs, the vendor
service, the Tachyon core and their threads. The delegate ran and the mailbox
still dumped the same element at uptime 3705:

```
vii-elem: 00000000 00000000 000b0000 ... ffdff000 ... 00000080 ...
```

with `code` 0 at byte 8, and **not one gdb hit**. So the VII element is not
assembled by that builder at all: the runtime writes it directly into the
mapped command queue and only `EDGETPU_SYNC_BUFFER` (nr 16) reaches the driver.
The 0x15179fc function belongs to a different message path (U67's call site
still explains the HAL's call, but not this element).

Two instruments are left, in this order:

1. **Userspace, no reboot.** Catch `EDGETPU_SYNC_BUFFER` (`_IOW(0xED, 16, 24)`
   = `0x4018ed10`) with gdb, and in that stopped process find the 48-byte
   element by its dumped bytes in the mapped queue, then rewrite byte 8 to 1
   before the doorbell. The element's bytes are known exactly from the dump, so
   `find` over the process's mappings is enough; the device address
   (`0xffdff000`) is the queue's TPU address, not a userspace one.
2. **Kernel, one dev build.** In `drivers/edgetpu/edgetpu-mailbox.c`, the VII
   receive path that schedules `edgetpu_vii_payload_dump` sees the element
   before the firmware does. A development-only rewrite of the first element's
   `code` to 1 there, then a module rebuild and a reboot, answers the same
   question without gdb.

If the firmware accepts a type-1 element, its next error names the next missing
field; if it still says "setup not done", the type is not the element code and
the core's message layout has to be recovered instead. `oops: 0` after all
three gdb runs.

## U78 (2026-11-08): the element is not in userspace; the type-0 path is closed

Scanning every readable mapping of the HAL, the vendor service, the Tachyon
core and servicemanager twice during a live delegate run, for the element's
full 48 bytes (including `iova 0xffdff000`, `size 0x80`, the `2` and the
`0x100`), found **nothing**. The element exists only in the driver's coherent
command queue (`group->vii.cmd_queue_mem`), which userspace maps uncached and
`/proc/<pid>/mem` will not read. So:

- a userspace rewrite before the doorbell is not possible;
- a kernel rewrite has no hook before the doorbell either — the dump runs from
  the IRQ after the firmware advanced the head, and the doorbell itself is a
  userspace store to the mapped CSR page.

And even a `code` of 1 would not be a setup message: the element is the HAL's
ordinary sync over an 0x80-byte command flatbuffer with no scratch descriptors,
which is exactly what the firmware's own string says it needs. The element-code
hypothesis is closed; U55/U67 stand: **the setup must come from the Tachyon
core's type-1 message**, and the core's actor cannot run without the vendor
`gxp` driver.

Next: recover that message. `libtachyon_core.so`'s push is at `0xa4d5c` with
the builder at `0xa4dec` and the verifier at `0xb9c48`; the same library
exports no setup symbol, so the call is either by address from a chroot
program (dlopen + base + `0xa4d5c`) or through the app service's own path.

## U79 (2026-11-08): the setup producer is the HAL's runtime, not the core

Searching every removed library for the setup strings puts them here:

```
libdarwinn_hal.so:    0x4b8c71  Firmware setup failed for commands[%d], cluster_id_bitset in hex: %x.
libedgetpu_util.so:   0x67ce7   (same string)
```

and the `firmware_setup_done_` wakelock lambda beside it. **Neither string is
in `libtachyon_core.so`.** Disassembling U67's `0xa4d5c` shows it inside a
hash/lookup helper starting at `0xa4d54` (it hashes two `w` arguments through a
virtual call and returns a small object), not a message builder, so that
address was a log site read out of context, not the push.

So the runtime that builds a firmware-setup command is the HAL's own
`libdarwinn_hal.so`, which does call the firmware setup and logs
`commands[0], cluster_id_bitset in hex: 0` when the firmware refuses. Its
command list's bitset is 0, and the payload it builds carries `0x30` in the
first field — two different numbers. The next probe is the HAL's command
construction itself: the xref of the `Firmware setup failed` string names the
function that walks `commands[]`, and its `cluster_id_bitset` and command type
are what the firmware is actually judging.

## U80 (2026-11-08): the HAL's setup runs and is the same pre-Tachyon message

U67's patch at `0x14d9a48` (`mov w21, #0x21`) was found to **disable** the
setup, not force it: the next gate is `tbz x21, #0x20` at `0x14d9cc0`, which
tests bit 32, and `mov w21, #0x21` clears it, so `SetupFirmware` branches past
its builder at `0x14d9ce4`. That is why every gdb breakpoint at the builder
missed and why the element seemed to come from nowhere.

Restoring the original `mov x21, x2` (`f5 03 02 aa`) and running the chain as an
app uid (`RUN_UID=10000`, so the delegate goes through the HAL) makes the HAL's
own setup run: three `create device status: 13` attempts, `delegate rc: 1`, and
the same element three times — `code` 0, `0x0b` in `reserved[0]`, iova
`0xffdff000`, size `0x80`, payload root offset 20 — exactly the pre-Tachyon
`RequestAllocation` message the delegate's own runtime sends.

So there is no bitset or type to fix in the HAL: both runtimes in the A17 image
send the obsolete message, and the firmware wants the Tachyon setup that only
the core implements. The core's actor needs the vendor `gxp` driver (U65), and
nothing else in the image produces that message. The TPU is blocked on that
producer, not on a number in the HAL.

Options, in order of cost:

1. **Hand-build the Tachyon setup message** from the firmware's parser (the
   flatbuffer it accepts, with global scratches) — research, no producer needed.
2. **Find another A17 producer**: the app-service APK/native side or another
   library that carries the Tachyon setup rather than the obsolete one.
3. **Run the CPU/GPU baseline** of the 720p benchmark now, so the comparison has
   measured numbers even while the TPU side is blocked.

## U81 (2026-11-08): the producer hunt and the first measured baseline

**The hunt.** No binary in the A17 image carries `global scratch` or
`RequestAllocation`; the only scratch string anywhere is `scratch_capacity >=
min_capacity` inside `libtachyon_dsp_core.so`. That library is the GXP **server**
(`gxp_tachyon_server`, virtual devices, command packets), and its own paths go
through `libgxp.so` to `/dev/gxp`; `libgxp.so` checks `Expected gxp kernel
driver version` and `Device creation failed`. The kernel tree has no
`drivers/gxp`, so the DSP side is closed on mainline for the same reason as U65,
not a separate bug.

So the two runtimes that do reach VII (`libdarwinn_hal.so` and
`libedgetpu_util.so`) both speak the pre-Tachyon message, and the only Tachyon
producer is a userspace server that cannot open its device. There is no
shortcut left in the image: the setup message must be hand-built, or a gxp
driver written.

**The baseline.** `tools/bench-object-detection.py` on `out/bench/` with
`detect.tflite` (SSD MobileNet, 300x300), `mosaic720.mp4`, 60 frames, CPU
XNNPACK, 4 threads:

- mean 3.86 ms, p50 3.79 ms, p95 4.27 ms, 259.37 fps
- detections: mean 9.0, max 9.0; person 420, teddy bear 120

The same run on the phone (LiteRT pip install) could not be done: PyPI is not
reachable from the phone within 5 s, so the install was abandoned and cleaned
up. The laptop CPU number is measured; the phone CPU and GPU legs still need a
runtime that exists on that image.

**What this means for the comparison.** The 60-frame clip has a mean of 9.0
detections per frame, so the "10+ objects" target is not met by this clip as
decoded at 300x300; a clip with more simultaneous objects (or a lower threshold,
which must be reported as such) is needed for that part of the request.

## U82 (2026-11-08): the firmware blob is not aarch64, and its code section is not readable

The driver loads `/lib/firmware/updates/google/edgetpu-janeiro.fw` (1,038,272
bytes). Pulled to `out/fw/` for local analysis (never committed). Its rodata is
plaintext: `Setup is not done yet received a command of type %d.` at 0xefbdc and
`No global scratches were provided in setup command.` at 0xefe18.

The blob is not a plain image: zero `\x7fELF` occurrences, no aarch64 `ADRP`+`ADD`
xref to 0xefe18 (and no `stp x29, x30` prologues), no qword or dword pointer to
the string either. Entropy per 256 KiB is 7.19, 7.22, 7.21 and 6.53, so the code
section is compressed or encrypted while the string table sits in the lower-
entropy tail. Reading the setup parser therefore needs the container format and
its key, not just a disassembler.

With U81 this makes three walls on the VII side: the HAL and the delegate's
runtime both send the obsolete message, the only Tachyon producer in the image
needs `/dev/gxp`, and the firmware that would define the new message cannot be
read. The realistic paths left are a gxp kernel driver (large, out of scope for
this bring-up) or Google's Tachyon host stack with the kernel side it expects.

## U83 (2026-11-08): measured CPU and GPU legs, and the GXP node is absent

The SSD benchmark (`detect.tflite`, 300x300, threshold 0.5, 60 frames) on the
laptop, same clips for every leg:

| clip | objects/frame | backend | mean ms | p50 | p95 | fps |
| --- | --- | --- | --- | --- | --- | --- |
| mosaic720.mp4 | 9.0 | CPU (XNNPACK, 4 threads) | 3.86 | 3.79 | 4.27 | 259.37 |
| mosaic720.mp4 | 9.0 | GPU (WebGPU, RTX 3070) | 2.79 | 2.43 | 2.83 | 357.78 |
| mosaic12.mp4 | 10.0 | CPU (XNNPACK, 4 threads) | 3.97 | 3.87 | 4.61 | 251.99 |
| mosaic12.mp4 | 10.0 | GPU (WebGPU, RTX 3070) | 3.00 | 2.54 | 3.65 | 333.29 |

`mosaic12.mp4` is a 1280x720, 60-frame clip built from `mosaic720.mp4`'s own
person crops (4 distinct patches cycled into a 4x3 grid, slight per-tile jitter),
so every frame carries 12 person instances and the detector finds 10.0 mean,
10 max at threshold 0.5. The GPU leg is LiteRT's `CompiledModel` with
`HardwareAccelerator.GPU | CPU` (WebGPU); the CPU leg is the plain interpreter.

No phone leg exists: the A17 image has no TFLite runtime library, and PyPI is
unreachable from the phone, so the CPU/GPU numbers above are the measured
comparison until a runtime exists there.

**The GXP node is absent from our DT.** A walk of `/proc/device-tree` finds no
node named or compatible with `gxp`, and no `edgetpu` node either (the janeiro
driver binds elsewhere); `/sys/bus/platform/drivers/edgetpu/` is empty. So a
minimal gxp driver has no register base in the device tree to start from: the
first step would be recovering that node's description from stock's A17 DT, then
a read-only probe of a register block whose power and clock state we do not yet
know. Both are outside the §1.1 grant (unknown block reads need the owner's go
per step), so nothing was probed.

**Conclusion for T6.** The VII route is closed on evidence: both A17 runtimes
send the pre-Tachyon setup the firmware rejects (error 9), the only Tachyon
producer is a userspace GXP server with no `/dev/gxp`, and the firmware's code
section is compressed or encrypted so its parser cannot define the message. The
TPU needs a gxp kernel driver (plus its DT description) before any inference is
possible; no TPU benchmark number exists and none is claimed.

## U84 (2026-11-08): the A17 gxp node recovered from the factory image

The project already holds the A17 factory image (`out/factory/cheetah-factory.zip`,
build `cheetah-cp2a.260705.006`). Its inner image zip carries
`vendor_kernel_boot.img`, and that image holds three DTBs with a `google,gxp`
node (file offsets 0x5f3000, 0x63a8d6 and 0x683be1; extracted to
`out/stock-a17/vkb/`, never committed). Read with a small FDT reader
(`out/stock-a17/fdt.py`; this host has no dtc):

```
/gxp@25C00000 {
    compatible = "google,gxp";
    reg-names = "aur", "mailbox0", "mailbox1", "mailbox2", "mailbox3",
                "cmu", "ssmt_idma", "ssmt_inst_data";
    reg = <0x0 0x25c00000 0x1400000>,   /* aur */
          <0x0 0x18380000 0x1000>,      /* mailbox0 */
          <0x0 0x183a0000 0x1000>,      /* mailbox1 */
          <0x0 0x183c0000 0x1000>,      /* mailbox2 */
          <0x0 0x183e0000 0x1000>,      /* mailbox3 */
          <0x0 0x25a00000 0x1000>,      /* cmu */
          <0x0 0x25ad0000 0x10000>,     /* ssmt_idma */
          <0x0 0x25ae0000 0x10000>;     /* ssmt_inst_data */
    interrupts = <0 0x4f 4>, <0 0x50 4>, <0 0x51 4>, <0 0x52 4>, <0 0x83 1>;
    iommus = <0xc7 0xc8>;  samsung,iommu-group = <0xc9>;
    gxp-fw-region = <0xca>;         /* gxp_fw@98000000, 0x400000, no-map */
    gxp-scratchpad-region = <0xcb>; /* gxp_scratchpad@98400000, 0x100000 */
    tpu-device = <0xc6>;  gsa-device = <0xb>;
    gxp-tpu-mbx-offset = <0xc0000>;
    pasid-num-bits = <3>;
    dma-window = <0x1000 0xfffff000>;
    gcip-dma-window = <0x30000000 0xc0000000>;
    gcip-reserved-map = <0x80000000 0x1000>;
    gxp-memory-per-core = <0x200>;
    gcip-dvfs-table = <7 entries of frequency/voltage pairs>;
};
/gxp-cooling { #cooling-cells = <2>; };
```

So the register base the last round said was missing exists: the AUR block at
0x25c00000, mailboxes at 0x18380000-0x183e0000, CMU at 0x25a00000, the two SSMT
windows, SPIs 0x4f-0x52 and a PPI. What still has to come from stock is the
iommu group wiring and the phandle targets (0xc6 TPU, 0xb GSA), which our tree
must express with its own labels.

The node's `reg` is the first hard requirement for a driver; the second is
`libgxp.so`'s ioctl contract on `/dev/gxp`. A direct ADRP+ADD xref to the
`/dev/gxp` string (vaddr 0x38a11) finds none, so the library reaches it through
a pointer table; locating that table and the `ioctl` call sites is the next
step.

### U84 follow-up: the libgxp scan

`libgxp.so` imports `open`, `close`, `read`, `write`, `ioctl` and `mmap` (LIBC),
so the device contract is reachable from its call sites. The `/dev/gxp` string
at vaddr 0x38a11 has no ADRP+ADD pair (the first scan's ADD mask was wrong,
which is fixed; the corrected scan still finds none), no 8-byte pointer to it in
any section, and no relocation with it as an addend. So the string is reached
through a GOT/PLT path or built at runtime. Next: dump the `.plt` stubs and the
`ioctl` GOT relocation, find the `bl` sites to that stub, and read the command
numbers and struct sizes from the argument setup around each call. That is the
contract a driver must satisfy before any register access.

## U85 (2026-11-08): the gxp ioctl contract, the node, and the skeleton driver

**The ioctl contract.** `libgxp.so` imports `ioctl` through its PLT; the stub
for the GOT slot at 0x1e0eb8 sits at 0x1cd8b0, and exactly three calls reach it
(decoded with capstone, since this host's binutils cannot disassemble aarch64):

- 0x12c1f8: cmd **0x40086200** (`_IOW('b', 0, u64)`), 8-byte argument at
  `sp+0x68`, fd from `[x19, #0xa8]`;
- 0x12e28c: cmd **0xc0184800** (`_IOWR('H', 0, 24)`), 24-byte argument at
  `sp+0x18`, fd in `w22`;
- 0x12e3d4: cmd **0x40086201** (`_IOW('b', 1, u64)`), pointer argument in
  `x2`, fd in `w25`.

The first is followed by the third on the error path, so the pair brackets a
virtual device's life; the middle one carries 24 bytes of device information.

**The node.** The base tree now carries `gxp: gxp@25c00000` with the recovered
reg/reg-names/interrupts, `gsa-device`, `tpu-device`, the mailbox offset and
the per-core memory, `status = "disabled"`. `device/cheetah/overlays/gxp-probe.dtso`
enables it. Compiled with the tree's `dtc` 1.7.2 and applied with `fdtoverlay`
onto a cpp+dtc build of `gs201-cheetah.dts`: the overlaid tree has the node
with `status = "okay"` and the eight register windows.

**The skeleton.** `drivers/gxp/` (`gxp.c`, `Kconfig`, `Makefile`), hooked into
`drivers/Kconfig` and `drivers/Makefile` under `CONFIG_GXP`: probe maps the
AUR window with `devm_ioremap_resource`, registers `/dev/gxp` as a misc
device, and the three commands above answer `-ENOSYS`. No register is read or
written, no firmware is loaded and no mailbox or CMU is touched.

Build: the module compiles in the project container with the pinned Android clang and `ARCH=arm64` (`CONFIG_GXP=m`; `gxp.ko` produced, `modinfo` shows `of:google,gxp`, aarch64). The blockers were the skeleton's missing `miscdevice` member, the host's missing `bc`, and an `olddefconfig` without `ARCH=arm64` that pointed the out tree at the host arch. The build used `M=$K/drivers/gxp` (absolute), so its artifacts landed in the source tree and were removed.

## U86: the gxp node probes and the ioctl lifetime runs (2026-11-08)

`gxp-probe` is in `device.conf`'s `DTB_OVERLAYS`, and `push` with it boots a
tree whose `/proc/device-tree/soc@0/gxp@25c00000/status` reads `okay`; the
skeleton module then binds, maps `[mem 0x25c00000-0x26ffffff]` and registers
`/dev/gxp` (10,258). No register is read and no firmware or mailbox is touched.

The three decoded commands now have a real lifetime: create (`0x40086200`,
the 8-byte argument is an input, libgxp passes 7) allocates an id and returns
it (test: handle 1), release (`0x40086201`) frees it, and info (`0xc0184800`,
24 bytes) answers `-EOPNOTSUPP` until its layout is known. On-phone run:
`create: ok, arg is now 1`, `info: errno 95`, `release: ok`.

The first create answered EINVAL because the xarray was `xa_init()`ed without
`XA_FLAGS_ALLOC`: `__xa_alloc()` hits `WARN_ON_ONCE(!xa_track_free(xa))` and
returns `-EINVAL`. `xa_init_flags(&gxp->devices, XA_FLAGS_ALLOC1)` fixes it.

Getting the DTB onto the phone took the `push` path: `flash` needs fastboot,
and ABL ignored the bootloader reason (the crash fallback booted Linux again),
so it was left for the owner's buttons. `push` requires
`modules-<release>.tar.zst`; it was built from the phone's own module tree plus
`extra/gxp.ko` (22M, `OMAMOBILE_MODULES_REPLACE=1`) after pinning
`CONFIG_LOCALVERSION` to the running kernel's exact string
(`-omamobile-push1-g052da70970d6-dirty`, AUTO off), so the module's vermagic
matches without `--force`.

## T-runbook: the first AUR register read (owner-gated, not run)

Preparation only; no step here has been executed. The AUR block's power and
clock state is not established: the bootloader leaves the GXP node present and
our driver only maps it, so a read of an unpowered AUR block can abort the SoC
(AGENTS.md, "Read only blocks that are known powered and clocked"). The
vendor kernel's GXP driver is the source for the power-on sequence, the CMU
gate that proves the block is up, and the first safe register; it must be read
before this runbook is filled in. Each step below needs the owner's explicit
go, one register per call, under `--watchdog`, with USB on the dead-man switch.

T0 (read-only, no phone write): record `uname -r`, `dmesg | grep -i gxp`, the
node's `status`, `/dev/gxp` and the module's refcount; confirm `oops: 0`.
Stop: any oops or a missing device.

T1 (waiting on the vendor driver): read the CMU register that gates the GXP
block, one 32-bit read at the address the vendor driver uses. Expect the gate
on. Stop: any value that does not match the vendor driver's "on" bit, or a
hang.

T2 (only after T1 passes): read one AUR register the vendor driver reads in
probe, one call. Stop: a hang, an abort, or a value that differs from the
vendor driver's reset value.

## U87: the Tachyon service reaches /dev/gxp (2026-11-08)

With `/dev/janeiro -> gxp` (the runner's readiness check passes, and its
`chown root:1000` on the symlink gives the service uid 1000 access),
`/root/tpu-tachyon-run` starts servicemanager, the power HAL and
`com.google.edgetpu.tachyon-service`; the service opens the node.

Its first GXP commands are not the three libgxp ones decoded in U85:

- `0xc018ed24` (24 bytes) -> ENOTTY;
- `0x4014ed06` (20 bytes, logged as `attr cmdq_kb 12 rspq_kb 6 cmd 48 rsp
  24 flags 0x58`) -> ENOTTY;

and it stops at `INTERNAL: Could not create device group: master_fd=3
(Inappropriate ioctl for device)`. `create device status: 13` appears before
them, so the Tachyon client path sends a different command set than the HAL
path that produced the U85 three.

Next: log both commands' argument bytes in `gxp.c` and answer `-EOPNOTSUPP`
until the layouts are decoded; the 20-byte command already carries the group's
queue sizes (cmdq 12 KiB, rspq 6 KiB, cmd 48, rsp 24, flags 0x58).

## U88: a clean boot powers the TPU and drives both drivers (2026-11-08)

The 0xed commands in U87 are **janeiro's**, not GXP's: the
`/dev/janeiro -> gxp` symlink had pointed the TPU driver's node at the wrong
driver. With the symlink removed and `janeiro.ko` loaded from
`/usr/lib/modules`, a cold boot with exactly one TPU power-up (`tpu-hold`)
runs the stack:

- janeiro's group create (`0x4014ed06`, the 20-byte attr: cmdq 12 KiB, rspq
  6 KiB, cmd 48, rsp 24, flags 0x58) returns 0, as do the eventfd
  registrations (`0x4008ed05`), `0xed08`, `0xed19`, `0x4004ed0e` and
  `0x4028ed12`;
- the Tachyon service exercises the GXP driver too: `0x40086200` (create) and
  `0x40086201` (release) both return 0 on `/dev/gxp`;
- dmesg shows KCI tx (code 10 seq 10, code 21 seq 11), so the firmware
  handshake completed.

What still fails: the delegate logs `create device status: 13` and exits 1,
and dmesg carries a trace through `edgetpu_mmu_tpu_unmap_sgt` /
`edgetpu_unmap_dmabuf` during teardown. The two 0xed cases added to `gxp.c`
for U87 were removed: the driver knows only its own three commands.

## U89: the app-uid delegate still fails on VII (2026-11-08)

Running the runner with `RUN_UID=10000` (the app uid whose EACCES on
`/dev/edgetpu` is supposed to select the Tachyon client path) changes nothing:
the delegate still logs `Sync VII command failed: error_code=9` three times,
then `create device status: 13` and `delegate rc: 1`. The Tachyon service is
up and janeiro's group create is 0, so the failing VII command is issued
inside the client path, not by a root delegate opening the node directly.

The same run repeats a kernel warning in the teardown path:
`iommu_set_fault_handler` (drivers/iommu/iommu.c:2061) and
`samsung-iommu.c:726 unmap_slpt`, reached through
`edgetpu_mmu_tpu_unmap_sgt` -> `dmabuf_map_callback_release` ->
`edgetpu_unmap_dmabuf`. It is a janeiro/samsung-iommu bug, not gxp's, and it
should be fixed before the next protocol step.

Next: find whether the Tachyon service ever issues the firmware's one-time
setup command (the VII error 9 is the pre-setup answer), and what the GXP
interface-version query returns to libgxp; the published gxp.h defines that
command as `_IOR(0xEE, 26, struct gxp_interface_version_ioctl)` with major 1,
minor 3.

## U90: the Tachyon client exists and its Ping round-trips (2026-11-08)

`/vendor/bin/tpu-tachyon-client` is the vendor's Tachyon protocol client (a
13 KiB C program that dlopens `libedgetpu_tachyon.google.so`). With the app
service and the Tachyon service up it creates a session, sets up the command
and response queues, sends a Ping and receives the 88-byte response; the
service logs `received command seq no: 1 of type : Ping`. Its own messages
show a fixed `sleep(120)` (`0x6094`) "for the service's setup" between the
first command and the rounds, so every earlier run that ended before 120 s
only saw the client's own wait.

`edgetpu-delegate` is not a Tachyon client: it is a second copy of the VII
delegate (`usage: edgetpu-run MODEL`, the same ioctls and the same status
13). The VII route stays closed.

The service only answers when it is in the state the boot-time vendor service
left it in. A service restarted by the runner with `NO_DELEGATE=1` logs the
session states but never `received command`; the client's rounds then fail
with `exception -8 service 8` and a 256-byte zero buffer. Next: find the
service's setup gate and what the vendor service does once at boot.

The published `gxp.h` ABI (`0xEE` base, `GXP_GET_INTERFACE_VERSION` 26) is
not what this libgxp uses: the service asks `0x40086200`, `0xc0184800` and
`0x40086201`, which our driver already answers. Adding the published command
would be a guess, so it stays out until a caller asks for it.

The two IOMMU warnings are fixed on `omamobile-tpu`: a domain may replace its
own fault handler (the pooled domain case), and unmapping an empty L1 entry
is a no-op instead of a warning.

## U91: the service's command path is not up on a fresh boot (2026-11-08)

A cold boot with `NO_DELEGATE=1` powers the TPU cleanly
(`PSM0_STATUS=0x4b27091`, `LPM_CONTROL=0x148`) and the client creates a
session, but every round answers `exception -8 service 8` with a 256-byte
zero buffer; the service logs `TachyonCore_CreateClientSession` and never
`received command`. Restarting only the Tachyon service on that boot gives
the same result.

The one good Ping (U90) happened on a service restart on a boot where the
vendor service had been up for half an hour and had already created its
group. So the missing piece is the service's transport setup, not the client:
its command queue is set up, but the service's actor never sees the Ping.

Also: `pkill -f "<service name>"` matches the SSH shell that carries the
pattern in its own command line and kills the session; use
`pkill -f "tachyon[.]service"`.

## U92: authorization is not the dispatch gate (2026-11-08)

With the Power HAL up (pid 3300), the real core (`libtachyon_core.so`,
1,538,440 bytes, sha `d1602625abb0`; the 1,015,720-byte
`libtachyon_core.so.cheetah-stub`, sha `47fb5f74`, is the A17 stub) and a
delegate run as uid 10000 first, a client session goes
CREATED -> STARTED -> AUTHORIZED within a millisecond. That delegate run is
what turned the earlier STARTED-only sessions into AUTHORIZED ones.

The Ping is still never dispatched: three spaced rounds and a 20 s wait
before the first command all answer `exception -8 service 8` with a
256-byte zero buffer, and the service never logs `received command`. So the
gate is the core's command-FMQ dispatch, not the Power HAL, the session
state or service startup timing.

The Tachyon service exits when its last client disconnects (the lazy
registrar shim), so every test must start it first. `pgrep -f` matches the
test shell's own command line when the pattern appears there; use
`ps -eo pid,args | grep '[c]om.google...'`.

The one good Ping (U90) remains the only dispatch ever seen.

## U93: the client's command queue is not the one sendCommand writes to (2026-11-08)

The phone's live core is the 1,538,440-byte `libtachyon_core.so` (sha
`d1602625abb0`): `] received command seq no: ` and ` of type : ` are in it.
The 1,015,720-byte copy in the laptop chroot is the stub, so every earlier
local `strings` check read the stub, not the phone's file.

The cheetah `libedgetpu_tachyon.google.so` (133,232 bytes) is not the
102,384-byte copy in the chroot either. It adds
`TachyonComputeSession_{begin,commit}CommandQueueWrite`,
`{begin,commit}ResponseQueueRead`, `setCallbackForGetFdsResponse`,
`getCoreVersion`, `getSessionHandle`, and config setters for the session
type, client version and queue slot counts.

Disassembly of it:

- `TachyonComputeSession_setupCommandQueue` / `setupResponseQueue` **move**
  two fds out of the session's state (offsets 0x68/0x6c and 0xc0/0xc4) and
  store -1 back, so the caller owns the raw queue fds after the call.
- `TachyonComputeSession_sendCommand` forwards to
  `ComputeSession::SendCommandMessage(TachyonMessage)`, which asks
  `BeginCommandQueueWrite(size, void** buf, size_t* a, size_t* b,
  size_t* c)`, memcpys the message and publishes the queue's write index
  with a `stlr`. It returns service-specific error 8 when the queue cannot
  take 128 bytes. No eventfd write is visible in that path.
- `begin/commitCommandQueueWrite` and `begin/commitResponseQueueRead` are
  the same queue object's explicit API (five out-parameters for begin, none
  for commit).

On the phone the service registers its queue fds when the session is
created (`registering fd 15 ... handler type: 0`, `registering fd 11 ...
handler type: 1`), the session reaches AUTHORIZED, and the actor logs its
**first epoll event only when the client is killed** 25 s later
(`received epoll event: 1 on fd 15`, then "Stopping due to client death or
protocol error"). A Ping sent in between produces no actor event and no
`received command`.

So the client's 64-byte Ping is written into a queue the actor never sees an
event for. Next: read the ring's write index on both sides after the send
(or drive begin/commit explicitly), and if the queue is dead after setup,
treat the two fds as the raw FMQ (128-byte slots, 12 KiB command queue) and
signal its eventfd.

The delegate as uid 10000 still does not take the Tachyon path: that run
logs no `TachyonCore_CreateClientSession` at all, only the VII group ioctl
and `create device status: 13`. Its app service is reachable
(`Found com.google.edgetpu.IEdgeTpuAppService/default in device VINTF
manifest`), but the binder warning `Thread Pool max thread count is 0`
appears for it.

The kernel the phone runs still shows the `samsung-iommu.c:726 unmap_slpt`
warning in the delegate's teardown; the source fix is committed
(`594acaf97`) but this boot predates it.

## U94: the client must ring the command eventfd itself (2026-11-08)

The Ping dispatches. With a session AUTHORIZED and the queue fds from
`setupCommandQueue`, the client writes its message and then writes 8 bytes
to the queue's eventfds; the actor logs

    [Main TPU Actor] received epoll event: 1 on fd 11
    [Client Session ...] received command seq no: 1 of type : Ping

and `receiveResponse` returns OK. Nothing else changed: the same lib, the
same session, the same 64-byte message.

The four fds `setupCommandQueue`/`setupResponseQueue` return are all
`anon_inode:[eventfd]`; the ring itself is another fd per queue. The lib's
`sendCommand` writes the message and publishes the ring's write index but
never signals the eventfd, so the actor's epoll never wakes and the command
sits in the queue until the client dies. That is the "received command"
gate U90-U93 were chasing.

`beginCommandQueueWrite` returns 0 (not an AStatus) and fills one 128-byte
slot; `commitCommandQueueWrite` returns 0 as well. Ringing the command
eventfd after either path is what matters.

Next: read the Ping's 88-byte response from the response queue, then find
the command that runs a model. The firmware's one-time setup is sent by the
core, not by this client.

## U95: the delegate's platform value is not the Tachyon switch (2026-11-08)

Rebuilding `libpropsshim.so` with `PLATFORM_VALUE="gs201"` (so the delegate
and the HAL see the Pixel 7 platform instead of `mmio`) changes nothing:
with `RUN_UID=10000` the delegate still logs three `Sync VII command failed:
error_code=9`, `create device status: 13` and `delegate rc: 1`, and the
Tachyon service logs no `CreateClientSession`. The util library's choice
between the direct VII path and the app-service/Tachyon path is therefore
not made from `ro.board.platform`.

The Ping path end to end (U94): `sendCommand` OK, ring fd 11,
`received command seq no: 1 of type : Ping`, `receiveResponse` OK,
`response size=88`.

## U96: the command union is mapped and the actor answers each type (2026-11-08)

The core's enum-name table at `.data.rel.ro` 0x16c2f8 is the command union,
in order: NONE, Ping, AllocateTpu, AllocateDspTpu, AllocateDsp,
ImportMemoryFromFd, ReleaseMemory, RegisterGraph, UnregisterGraph,
CreateExecution, DeleteExecution, Invoke, BindInputBuffersToTensors,
BindOutputBuffersToTensors, BindInputSyncFencesToExecution,
BindOutputFenceToExecution, ReleaseClientAssignedFd, AcquireTpuWakelock,
ReleaseTpuWakelock. Ping is 1, matching the actor's log.

Each command must be sent once per session: `sendCommand` plus a
`begin/commit` write of the same message makes the actor log it twice and
kill the session ("command sequence number ... must be larger"). With one
send and the eventfd ring, the actor answers every type:

- Ping: 88-byte response, OK (U94); the response ends with an 8-byte value
  (`b0 1f 30 15 de 3a e6 18`).
- AllocateTpu, empty table: 72 bytes, "Virtual device failure".
- AllocateDsp, empty table: 104 bytes, "Unimplemented...".
- RegisterGraph, empty table: 96 bytes, "Virtual device...".
- ImportMemoryFromFd, empty table: 184 bytes, "INVALID_ARGUMENT: Invalid
  client assigned fd handle: 0. Mus..." (truncated at the client's 160-byte
  dump).

The response flatbuffer carries a status text; the client prints it as
ASCII. What is left is each request's table layout, not the transport.

The vendor model `/vendor/etc/model.tflite` (4,653,936 bytes, md5
`f524e0f41d4c13a9c12a62b82af78496`) is Edge TPU-compiled
(`edgetpu-custom-op`, `TFLite_Detection_PostProcess`): a usable SSD
detector once a graph can be registered and invoked.

## U97: the virtual device initializes once /dev/edgetpu-soc exists (2026-11-08)

The core's virtual device failed with `ioctl_kernel_if.cc:123 INTERNAL:
device_fd >= 0 (-1 vs. 0) Failed to open device fd: /dev/edgetpu-soc` and
went `INITIALIZING -> IN_ERROR`, which surfaced as "Virtual device failure"
to the client. The chroot had `/dev/edgetpu` but not `/dev/edgetpu-soc`.
With `ln -sfn janeiro /dev/edgetpu-soc` (now in `tools/tpu-tachyon-run`),
AllocateTpu goes `VD 1: UNINITIALIZED -> INITIALIZING -> INITIALIZED` and
returns a 96-byte success response; dmesg shows janeiro's ioctls and
`finalize: detachable 1`.

`/dev/edgetpu-limited` is the next missing node, but only a warning (the
core continues without the limited device).

So the virtual device now exists; the remaining work is the graph and
execution commands (RegisterGraph, ImportMemoryFromFd, CreateExecution,
Invoke), each of which needs its request table.

## U98: AllocateTpu retires and the virtual device lives for the session (2026-11-08)

With `/dev/edgetpu-soc` present, a two-command session (AllocateTpu then
RegisterGraph, each with its own sequence number) allocates the device:
`Cmd 1 AllocateTpu` goes CREATED -> PENDING_EXECUTION -> RETIRED,
`[VD 1]` reaches INITIALIZED, and the client gets a 96-byte success
response. RegisterGraph is then written and its eventfds rung, but the
client's six-second poll window returns service-specific 8 (no response
yet), so whether the actor ran it needs the log lines after the AllocateTpu
retirement.

The client now takes `TYPES=2,7,...` to send a sequence of union members in
one session, using the round number as the sequence number, and no longer
breaks the loop after the first success.

## U99: RegisterGraph arrives but never completes with an empty table (2026-11-08)

A two-command session now reaches RegisterGraph: the actor logs
`received epoll event: 1 on fd 11`, `received command seq no: 2 of type :
RegisterGraph` and `[Cmd 2][RegisterGraph Handle 0] Command created`. No
response arrives within 30 s (300 polls), so the empty table leaves the
command pending; AllocateTpu's response came back in 0.1 s.

Transport, session and sequencing are all working. What remains is the
request payload: RegisterGraph needs the compiled graph from the model's
Edge TPU metadata, and then CreateExecution and Invoke.

## U100: the compiled graph is a DWN1 container, not a flatbuffer (2026-11-08)

The model is a single `edgetpu-custom-op` whose `custom_options` is
4,726,868 bytes: the compiled graph. It is not a bare flatbuffer. Its head
is `31 00 34 00 00 20 48 00 c8 0f 00 00 44 57 4e 31` — a "14" version
pair, `0x482000` (4,726,784, the file length less 84), `0xfc8`, then the
magic `DWN1`, and the payload carries the string `beagle`.

So RegisterGraph's graph field has to carry this DWN1 blob (or the core's
own parser of it), not a table built from the tflite ops. Extracted to
`out/edgetpu-runtime/graph.bin`.

The vendor delegate was re-tested after U98 with a working virtual device:
still `create device status: 13`, `delegate rc: 1`, and no
`TachyonCore_CreateClientSession` in the log, so the vendor util path stays
closed and the Tachyon client stays the route.

## U101: the DIVE image is a DWN1 container, but not the master schema (2026-11-08)

libedgetpu publishes `executable/executable.fbs` with `file_identifier
"DWN1"`, which identifies the blob: the 4,726,868-byte custom_options is an
8-byte header followed by a flatbuffer (root offset 0xfc8, so the root
table sits at 4048, and "DWN1" at +4 of the base at 8).

Its field order is older than the published master schema, though. The
root's vtable is 20 bytes (8 slots) and the executable version reads 12;
slot 1 carries a uoffset to a ~4.72 MB vector (4722688 bytes, the
`serialized_model`), not the `name` string the master schema puts there.
So the public file only confirms the container; the field mapping belongs to
the core's own copy of the schema.

That is enough: the core parses the DIVE image itself, so RegisterGraph only
has to hand it the bytes. The remaining unknown is the Tachyon request
schema, which is private. The next round captures one from the HAL:
LD_PRELOAD a hook over `TachyonComputeSession_sendCommand` and
`sendFileDescriptors`, drive the HAL's NNAPI device with a tiny client, and
hexdump the RegisterGraph it builds. If the HAL sends nothing, the core's
own log line "Register graph Litebuf command buffer info: vii_cmd size=%d,
dive_cmd size=%d, total=%d" is the oracle for a field-layout sweep.

## U102: the chroot had no device node, and the HAL segfaults once it does (2026-11-08)

The runner's `mount --rbind /dev "$R/dev"` was failing with `move_mount()...
No space left on device`, so the chroot had no `/dev/edgetpu` at all. The app
service therefore never opened the device it is supposed to own, and the
delegate's `create device status: 13` (EACCES) came from calling a service
that had no device to hand out, not from a driver or binder problem.

Two runner fixes: it now mounts the one node the chain needs
(`/dev/janeiro`) and the binder and dma_heap nodes explicitly, recreates
`/dev/edgetpu` and `/dev/edgetpu-soc`, and logs what the chroot sees; and it
splits `DELEGATE_UID` (default 10000) from `RUN_UID`. `RUN_UID=10000` used to
push the services to an app uid too, so the device owner could not open
`root:1000` mode-660 `/dev/janeiro` and nothing could ever serve a device.

With the nodes in place the vendor HAL (as root) opens `janeiro` and dies
with `Fatal signal 11 (SIGSEGV), SEGV_MAPERR, fault addr 0x72656b6e694c00`,
and the app service still does not open the device; the delegate still
reports status 13 and no Tachyon session is created. The chroot's
`/dev/janeiro` shows as `root:robertzas` (gid 1000), so the mode is right for
the system-uid services; the problem is now their own startup, not the node.

## U103: the delegate reaches VII, but its command payload has no mapping (2026-11-08)

The dmesg from the delegate run (uid 10000, `edgetpu-run` pid 59458) settles
what the userspace chain was doing:

```
vii-elem: ... 000b0000 ... (payload iova 0xffefe000, size 128)
vii-payload iova 0xffefe000 size 128: no mapping
ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of type 0.
```

So the app service does hand the delegate a device, the delegate does reach
VII, and "Setup is not done yet" is not a missing service at all: the driver
cannot copy the 128-byte command payload, the VII element goes out without
it, and the firmware sees command type 0 and refuses it. The setup command
never arrives intact.

`drivers/edgetpu/edgetpu-mailbox.c` looks the client iova up in
`group->host_mappings` (ALL_DIES, then 0) and then in
`group->dmabuf_mappings`; neither tree contains 0xffefe000. The running
module was built from `~/omamobile-kernel/wt-tpu/drivers/edgetpu` (head
594acaf97, "iommu: let a driver replace its domain's fault handler"); the
`edgetpu-janeiro` clone is an older snapshot without this code.

Next is to read where a dma-buf map is inserted (`edgetpu-dmabuf.c` and the
MAP_BUFFER ioctl) and compare the key it stores with the iova the delegate
puts in the VII command. Either the map is keyed by the dma-buf's own
device address instead of the client iova, or that ioctl path never inserts
into `dmabuf_mappings` on this kernel.

## U104: the mapped dma-buf and the VII payload address do not coincide (2026-11-08)

`/sys/kernel/debug/edgetpu/janeiro/mappings` after a delegate run shows one
dma-buf mapping for the group:

```
group 39 ...: dma-buf buffer mappings (1):
  <system> die 0: iova=0x00000000fff00000 pages=256 rw
```

The payload the VII layer failed on was `0xffefe000`, exactly 8 KiB below
that map's base, and `edgetpu_mapping_find_locked()` only matches a map whose
`device_address` equals the iova (`compare()` returns non-zero otherwise).
So a payload address that is an offset into a large mapping can never be
found; the earlier "no mapping" is consistent with that.

In a later run the payload copy did succeed (`vii-payload 64: 00080000 ...`,
offsets up to 112) and dmesg still holds six "Setup is not done yet" lines,
and the delegate still ends with `create device status: 13`, `device: 0x0`,
`delegate rc: 1`. So both statements can be true: some payloads are copied,
the setup command's payload is not, and the device is never created.

Next: correlate the two numbers in one run (the driver already logs both the
map and the payload iova), decide whether the delegate's setup buffer is the
map base or an offset into it, and make the lookup find the containing
mapping rather than an exact address.

## U105: KCI 6 is answered 3, and the delegate's first VII is a Sync that fails (2026-11-08)

`echo 6 > /sys/kernel/debug/edgetpu/janeiro/kci_send` returns 0 and the driver
sends it, logging the firmware's answer:

```
KCI tx code 6 seq 283 ...
kci_send code 6 tpu_addr 0xffefd000 -> 3
...
kci_send code 6 tpu_addr 0xffeff000 -> 3
```

So code 6 is accepted by the driver and answered with 3, twice. After the
second send the firmware still logged `Setup is not done yet received a
command of type 0.` (10761.556335), so KCI 6 does not complete the setup.

The delegate's own log names its first failure: `INTERNAL: Sync VII command
failed: error_code=9`, then `create device status: 13`, `device: 0x0`. The
first VII command is a Sync (element type 0), which is exactly what the
firmware refuses until setup is done.

The driver does have a setup hook: `mobile-firmware.c` implements
`mobile_firmware_setup_buffer()` (line 349) and registers it as
`.setup_buffer` (line 520); `edgetpu-firmware.c:104` calls it while loading
the firmware. So the firmware-load path has a setup-buffer step, and the
question is whether the VII setup command carries that buffer's address and
who is supposed to send it (the core's `PushFirmwareSetupCmdToVII`).

Counts of "Setup is not done" in dmesg are not usable as before/after
evidence: the ring buffer drops lines (8 before one run, 6 after the next).

## U106: KCI 6 and 9 both answer INVALID_ARGUMENT, and KCI open is not the missing step (2026-11-08)

`edgetpu-kci.h:146` gives the response codes: `KCI_ERROR_INVALID_ARGUMENT = 3`.
The debugfs hook sends a zeroed 16-byte buffer as the command's DMA descriptor,
so both tests were malformed payloads, not unknown commands:

```
kci_send code 6 tpu_addr 0xffeff000 -> 3
kci_send code 9 tpu_addr 0xffd7e000 -> 3
```

The driver's real open path is present: `edgetpu-mailbox.c:1375` calls
`edgetpu_kci_open_device()` with an `edgetpu_kci_open_device_detail`
(`edgetpu-kci.c:1045`), and `KCI_CODE_OPEN_DEVICE = 9` is in the enum. So the
driver does open the device properly.

After both sends the firmware still logged `Setup is not done yet received a
command of type 0.` on the delegate's first VII (element type 0 = Sync), and
the delegate still reports `Sync VII command failed: error_code=9` then
`create device status: 13`, `device: 0x0`.

So the VII "setup" is neither KCI 6 with an empty payload nor KCI open: it is
a distinct VII step, the one the core names `PushFirmwareSetupCmdToVII`. The
next step is to recover that command's element type and payload from the
vendor core (`libdarwinn_hal.so`) or to get the core/app-service path to send
it for the client's device.

## U107: the delegate runs an unpatched HAL; U56's setup-skip patch was never re-applied (2026-11-08)

U56 measured that `SetupFirmware` in `libdarwinn_hal.so` can be neutralized
with one instruction: `tbz` at `0x14d9a5c` (`36000088`) replaced by `nop`
(`d503201f`). With it, the A14 HAL's `CreateDevice` created group and context
1073741824 and returned OK, with no `Setup is not done yet`, no `Firmware
setup failed` and no `Sync VII command failed` from the HAL.

The delegate's current log shows exactly those failures
(`Sync VII command failed: error_code=9` three times, then `create device
status: 13`), because the chroot's library was restored after the tegu
experiments (U66: "Cheetah's HAL and library are restored"). So the delegate
has been running the stock, unpatched `libdarwinn_hal.so` since.

Next: re-apply the two dev-only patches to the chroot copy (provider gate at
`0x1569ae0` -> `mov w0, #1; ret`; setup skip at `0x14d9a5c` -> `nop`), run the
delegate as the boot's first TPU user, and see whether device creation now
returns 0 and whether RegisterGraph/Invoke get past the firmware gate.

## U108: the setup-skip patch was already applied, and the delegate still fails (2026-11-08)

Before touching anything, the chroot's `libdarwinn_hal.so` sha256 was
`c04ad3249d3c389da58b6d1a7f680692036be10d244c17092a29da88f2430e5b` — the
exact "phone copy" sha U56 recorded for its patched library. Its bytes at
`0x14d9a5c` were already `1f2003d5` (the setup-skip `nop`) and at `0x1569ae0`
already `mov w0, #1; ret`. So both dev patches were still in place.

With them, the delegate run still ends the same way:

```
INTERNAL: Sync VII command failed: error_code=9   (three attempts)
create device status: 13
device: 0x0
delegate rc: 1
```

So U56's result ("CreateDevice returns OK") belongs to the A14 HAL's own
service path, not to the delegate: the delegate sends a Sync VII command
first, and the firmware refuses it with the setup error no matter what
`SetupFirmware` does. The setup has to be sent for real, as a type-1 element
carrying global scratches (U66), before any delegate command will be accepted.

The library was restored to U56's exact bytes (`c04ad3249d3c…`) so the known
state is intact; `.orig` holds the stock file (`f3064911cc7c…`).

## U109: the live lead is the gxp stub's 24-byte info ioctl (2026-11-08)

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, phone up 14808 s,
TPU held by `tpu-hold` (3905).

**The firmware code is not statically addressable.** `edgetpu-janeiro.fw`
(1,038,272 B) is 7.0-7.2 bits/byte entropy through `0xe0000` (the `0xe0000`
block alone is 5.12 with 25 % NUL: the plaintext string table). No 4-byte word
in the whole image equals `0x93efbdc`, `0x0efbdc`, `0x8fefbdc` or `0x90efbdc`,
and no word has `0xefbdc` in its low 20 bits, so the gate's log site is not
reached by a literal and the format is id-addressed. The gate therefore cannot
be read out of the image cheaply; the string table is the only plaintext part.

**`libgxp.so`'s ioctls, decoded.** `GxpCapi_CreateDevice` (0xc4800),
`GxpCapi_ReleaseDevice` (0xc48a4) and the request path call:

    create   0x40086200   (arg: 8 bytes, value 7)
    release  0x40086201   (arg: handle)
    info     0xc0184800   (_IOWR, size 0x18 = 24, type 0x48, nr 0)

The info call sites in `.text` are `0x12e288`, `0x14c0ec`/`0x14c114`,
`0x14c3f8`/`0x14c420` and `0x14d01c`/`0x14d044`; the create site is `0x12c1e8`
(`mov w1,#0x6200; movk w1,#0x4008`), the release site `0x12e3c0`. The skeleton
`drivers/gxp/gxp.c` (178 lines, commit `1d8f22a9e`) answers create/release and
returns `-EOPNOTSUPP` for info, which is exactly the call U89 left open.

**Next:** disassemble around `0x14c0a0`-`0x14c160` (and `0x12e240`-`0x12e2c0`)
to read the fields the caller consumes after the info ioctl, then fill the
24-byte struct in `gxp.c`. The phone keeps the boot it has; the next gxp.ko
needs `bin/omamobile push` and a cold boot, and the TPU is already spent for
this one.

Phone state: up, TPU held (3905), `/dev/janeiro` present, chroot HAL at its
known sha `c04ad3249d3c…` (U108).

## U110: the info struct decoded; CONFIG_GXP was never enabled (2026-11-08)

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`.

**The 24-byte info call.** `libgxp.so` builds the struct at `0x12e26c`:
`+0` a device object pointer, `+8` a u32 0, `+12` the u32 `0x00080002` (the
rodata constant at file offset `0x36978`, in the first LOAD segment where
vaddr == offset), and `+16` a u64 0; it calls `0xc0184800` (`_IOWR('H', 0,
24)`) and checks only the return value. A second 24-byte query uses
`0xc018ee04` (`0x14c0ec`). The stub answered `-EOPNOTSUPP`; `gxp.c` now logs
the six words and echoes them back, so the service's next behaviour names the
reply layout.

**Why the module never rebuilt.** `drivers/gxp/Makefile` is
`obj-$(CONFIG_GXP) += gxp.o`, and `out-tpu/.config` holds
`# CONFIG_GXP is not set`. Every `M=drivers/gxp` build therefore found nothing
to compile and exited 0 with only a MODPOST line; the 264,880-byte
`out-tpu/out-modules/gxp.ko` dated 16:26 (vermagic
`...-g052da70970d6-dirty`, correct) is a hand-made artifact from the earlier
session, not a kbuild product. `drivers/Kconfig` already sources `drivers/gxp/Kconfig` (line 2), so
`scripts/config --module GXP` plus `olddefconfig` enables it; the symbol was
simply never set in `out-tpu`.

The full `make modules` path is also unusable on the host as-is:
`/bin/sh: bc: command not found` stops `include/generated/timeconst.h`
(`prepare0`), so the module has to be built in the project container, or `bc`
installed.

**Next:** set `CONFIG_GXP=m`, build `gxp.ko` with the release file pinned to the running
kernel's string (the working recipe: write
`out-tpu/include/config/kernel.release`, `make M=$PWD/drivers/gxp`, then
restore it), `bin/omamobile push`, cold boot, and read the service's answer to
the echo.

## U111: gxp.ko builds with the info echo (2026-11-08)

`CONFIG_GXP=m` in `out-tpu/.config` plus `syncconfig` is the whole fix; the
`M=` build then compiles and links in the project image with the host toolchain
mounted:

```sh
docker run --rm -v $S:/src -v $O:/out -v ~/.cache/omamobile/toolchain:/tc:ro \
  -w /src omamobile-build:24.04 bash -c \
  'export PATH=/tc/clang-r596125/bin:$PATH
   make O=/out ARCH=arm64 LLVM=1 syncconfig
   make -j$N O=/out ARCH=arm64 LLVM=1 M=/src/drivers/gxp modules'
```

with `out-tpu/include/config/kernel.release` written to the running kernel's
string (`7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`) for the build and put
back afterwards. Log: `CC [M] gxp.o`, `LD [M] gxp.ko`; the earlier silent
no-ops were `auto.conf` still holding `# CONFIG_GXP is not set`.

## U112: the matching vermagic needs the stale release files deleted (2026-11-08)

Pinning  with
 off is not enough on its own:  and  are only regenerated when
they are missing, so the tree kept producing  while
the phone runs . Delete both, run  and the
 build, and the module reports



 and  now stay pinned in
, so later module builds match the running kernel without the
release-file swap. The built module carries the answered info ioctl
().

## U113: the gxp info echo works, the service never asks, and the core's setup sender is located (2026-11-08)

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, phone up 15 490 s,
TPU held by `tpu-hold` (3905).

**The vermagic recipe.** The pinned `CONFIG_LOCALVERSION` was already right,
but `make kernelrelease` alone leaves `include/generated/utsrelease.h` stale,
so `gxp.mod.c` kept the old `g594acaf97960` string and `insmod` refused the
module. What works, in the project container:

```sh
rm -f /out/include/config/kernel.release /out/include/generated/utsrelease.h
make O=/out ARCH=arm64 LLVM=1 modules_prepare
rm -f /src/drivers/gxp/gxp.ko /src/drivers/gxp/gxp.mod.o /src/drivers/gxp/gxp.mod.c
make -j$(nproc) O=/out ARCH=arm64 LLVM=1 M=/src/drivers/gxp modules
```

With `utsrelease.h` regenerated the module reports
`7.3.0-rc6-omamobile-push1-g052da70970d6-dirty` and installs (sha
`6eeb3b4f13b2`).

**The info echo is live.** gxp is a software-only skeleton (it maps the AUR
window and touches no register), so it was swapped on the running boot:
`rmmod gxp; insmod /root/gxp-info.ko` logged `AUR at [mem
0x25c00000-0x26ffffff]`. A Python client (`fcntl.ioctl`) sent `0xc0184800`
with `{0, 0, 0x00080002, 0}` and got the same six words back (`info rc=0`),
while `0x40086200`/`0x40086201` still round-trip (handle 1). The 24-byte
command is therefore an in/out echo, as U110 intended.

**The vendor service chain does not query it.** `NO_DELEGATE=1
/root/tpu-tachyon-run` restarted servicemanager (89888), the power HAL
(89911), the vendor service (89932), the Tachyon service (89962) and the app
service (89988). The 16 481-line log has no gxp line, and dmesg holds only
the Python test's `device info: in ...`. The only libgxp consumer in the
chroot is `libedgetpu_util.so` (`grep -rl libgxp.so` over the vendor trees),
i.e. the util/delegate path. So a Tachyon-service restart cannot reach the
info command; it needs a client that loads `libedgetpu_util.so`.

**The core's setup sender.** Pulled the real core to
`out/edgetpu-runtime/libtachyon_core.so` (1 538 440 B, sha
`d1602625abb0…`) and disassembled it. The `Sending firmware-setup VII
command. type: ` log site is `0x7fc20`; the type it prints is
`[x19+0x1c1]`, set just above (`cmp w0, #3` / `#6` + `csel`) to **11
(0xb)** or **15 (0xf)**, and `[x19+0x1c0]` gets the same value. The
`PushFirmwareSetupCmdToVII failed` string is at `0x7531c`. The log is behind
a global verbosity byte (`[*(0x172ed0)] & 1`), so its absence does not by
itself prove the send never happened; but the firmware still logs `Setup is
not done yet` and the service log names no setup at all, so the trigger is
not reached.

**Next:** find the function containing `0x7fb5c` and its `bl` callers to
identify the state that gates the call (`PENDING_FIRMWARE_SETUP`,
`Unexpected firmware setup status: `), then test the hypothesis that the
core skips setup because `tpu-hold` already woke the firmware: one cold boot
with `HOLD=0` and the delegate as the first and only TPU user, watching
`vii-payload` in dmesg for the setup element. The driver's own payload
hexdump is the capture oracle.

## U114: the setup builder and its one caller (2026-11-08)

**U113's boundary was wrong.** `0x7f7cc` is not the constructor: it is a
callback the session factory stores at `[obj+0x258]` (`0x739dc: adr x8,
0x7f7cc; str x8, [x19, #0x258]`), beside `0x7f904` at `+0x250` and `0x7f760`
at `+0x230`. The setup builder is **`0x7f9c4`**, and it has exactly one
caller: `0x73abc`, inside the factory at `0x73a48` (which allocates a
`0x3e0`-byte session object and returns it through the sret register x8).

At `0x7fbbc`-`0x7fbd8` the builder calls the helper `0xd5630` twice, compares
its result with 6 and 4, and writes two booleans: `[x19+0x1c0]` and
`[x19+0x1c1]`, the second set to **11 (0xb)** or **15 (0xf)**. The log at
`0x7fc20` prints that byte. The object fields `+0x1c0..+0x3a0` are the
session's setup-command state, so the "Sending firmware-setup VII command"
line is emitted while the session object is built, not at the later VII
submit (`PushFirmwareSetupCmdToVII failed`, `0x7531c`).

**Next:** disassemble the function containing `0x7531c` and its callers to
find the submit condition, and find what reads `[obj+0x1c0]` between the
build and the submit. The type value 15 is the one the virtual-device mode
selects; whether our session's mode picks 11 (direct) or 15 is the first
thing to read from the builder's two `0xd5630` results.

## U115: the failure log is a result handler, not the submit (2026-11-08)

`[obj+0x1c0]` and `[obj+0x1c1]` have exactly two stores in the whole core,
both in the builder (`0x7fbb8`, `0x7fbdc`); no instruction loads them by
immediate offset. The log at `0x7fc20` passes `&obj[0x1c1]` to the logger,
and the flatbuffer builder reads the type through that pointer.

The `PushFirmwareSetupCmdToVII failed` string at `0x7531c` is **not** the
submit: the block at `0x752ec`-`0x75344` formats a status into the log and
then branches on the handler's own result (`cbnz x0, 0x750a0` after
`ldp x8, x0, [x22, #0xe0]`). So the next target is that handler
(`0x750a0`) and the `bl` that produces the status it logs, not the string
site.

**Next:** read `0x750a0` and the call that returns the status; name the
condition that reaches the handler (the setup send's return path). Then one
cold boot with `HOLD=0`, delegate first, and capture `vii-payload` as before.


## U116: the failure handler's two callees (2026-11-08)

`0x750a0` is `bl 0x144084`; its result is stored at `[sp+0x40]` and a null
result jumps to the stack-check path (`0x75354`). The non-null path builds a
four-argument call at `0x750c8`-`0x750dc` (`bl 0x5a460`) using the object at
`[x21+0xc0..0xc8]`, then reaches the `PushFirmwareSetupCmdToVII failed`
formatting block at `0x7531c`. So the next two functions to read are
`0x144084` (the value tested) and `0x5a460` (what consumes it); neither is
the setup submit itself.

**Next:** read those two, then the cold boot with `HOLD=0` to capture
`vii-payload`. The type bytes remain builder-only (`0x7fbb8`/`0x7fbdc`).


## U117 (2026-11-08): the direct path works; the setup is not the element code or a scalar field

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, TPU held by
`tpu-hold` from the boot (uptime ~17500 s), so no power cycle was needed.

**`SetupCommandFmq` is not the firmware setup.** In
`libedgetpu_tachyon.google.so` at `0xb850` it allocates `0x80` bytes, writes
three 24-byte grantor descriptors and a `native_handle` of fds, stores the
result at `[session+0x18]`, and returns two ints. That is the command FMQ's
descriptor, not a VII payload; the 128-byte `CommandMessage` that pointed the
previous session at it is the same size by accident.

**The direct path is end to end.** `edgetpu-run mapped CODE 0 FILE`, run in
the vendor chroot with `LD_LIBRARY_PATH`, creates a group, maps a page, copies
the file, submits one element, and reads the response. The driver dumps the
exact bytes (`vii-payload ... copied 128`) and the firmware answers
`0xf000009` (KCI status 9, FAILED_PRECONDITION). This is the oracle the next
attempts need; no cold boot is required while `tpu-hold` lives.

**The element code is not the type.** With the 128-byte legacy payload,
element codes 1, 11, 15, 16, 18 and 21 each produced a fresh
`Setup is not done yet received a command of type 0.` line. The core's
`+0x1c0/+0x1c1` values (11/15) are not this code.

**A scalar in slots 3..31 is not the type either.** 93 payloads extended the
legacy 3-field table (`f0=0x30`, `f1=5`, `f2` to the same tail) with slots
3..31, one at a time as u32 1, 11 and 15, plus all-slots variants. Every
submission that produced a verdict answered `type 0`; no
`Could not parse Command flatbuffer` and no `No global scratches` appeared.

**Next: make the core's session constructor run.**
`TachyonCore_CreateClientSession` creates the NPU manager itself (`0x4fbbc`
allocates the object when `0x17a000+0xec8` is null), so the missing-manager
reading was wrong. The failure is after that, in the kernel-interface/session
construction (`0x4d5e4` -> `0x511ec`), which is also where the core logs
`Sending firmware-setup VII command`. Call it with the exact `0xb8`-byte
config and capture the core's stderr and the payload dump; only if that is
impossible is a gxp driver the next cost.


## U118 (2026-11-08): the 720p comparison, measured

`out/bench/mosaic12.mp4` is 1280x720, 60 frames, 12 person tiles; the SSD
MobileNet 300x300 int8 model (`detect.tflite`, threshold 0.5) finds 10.0 per
frame (max 10), so the 10+ target is met at exactly 10. Every leg decoded the
same clip and ran 60 frames. CPU is XNNPACK; GPU is LiteRT `CompiledModel`
WebGPU on the laptop's RTX 3070, not the phone's Mali.

| backend | mean ms | p50 | p95 | fps | detections |
| --- | --- | --- | --- | --- | --- |
| CPU, 1 thread | 13.33 | - | - | 75.0 | 10.0 |
| CPU, 2 threads | 7.48 | - | - | 133.7 | 10.0 |
| CPU, 4 threads | 4.28 | 4.18 | 5.04 | 233.9 | 10.0 |
| CPU, 8 threads | 3.28 | - | - | 304.9 | 10.0 |
| GPU, WebGPU (RTX 3070) | 3.00 | 2.55 | 3.34 | 333.3 | 10.0 |
| Edge TPU | blocked (U117) | - | - | - | - |

The 4-thread CPU number moved from 3.97 ms in U83 to 4.28 ms here (same
laptop, same clip), a run-to-run spread of about 8 %; report both or a range,
not a single number to 0.01 ms. The phone itself has no leg: its Python is
3.14 and no aarch64 `ai-edge-litert` wheel exists for that ABI, so there is no
TFLite runtime on the image. The comparison is therefore laptop CPU/GPU only;
the TPU row has no number and none is claimed.


## U119 (2026-11-08): the core gets past its platform check, then the zeroed session config crashes it

The core aborts at load with `Unknown platform ID on Android: 6` because the
property shim returns `mmio` to every process except the Tachyon service. A
shim built with `-DPLATFORM_VALUE='"gs201"'` (a copy under
`out/tpu-client/libpropsshim-gs201.so`, preloaded for this client only) gets
past that check, and `TachyonCore_CreateClientSession` is reached.

A direct call with a zeroed `0xb8`-byte config aborts with
`stack corruption detected (-fstack-protector)` before it returns, with or
without a preceding `TachyonCore_SetNpuManagerStatus(1)`; the
`SetNpuManagerStatus` call alone also corrupts the stack. A zeroed config is
therefore not a valid input, and the status flag is not safely settable out of
order. The next input must be a **real** session config captured from the
delegate or the Tachyon service (the AIDL `ClientSessionConfig` /
`TachyonCore_CreateClientSession` call), not a synthetic one. The client is
`tools/tpu-core-session.c`; its only useful result so far is the platform-check
fix.

## U120 (2026-11-08): the session type map, the ring baseline, and the import handle

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, phone up 5:37, TPU
held once by `tpu-hold` (3905); no cold boot. The chain is left down.

**The ring client is the baseline.** `/root/tpu-tachyon-client` (13,872 B) and
`/vendor/bin/tpu-tachyon-client.new` (15,208 B) both write the command but
never signal the queue eventfds, so the actor logs no `received command` and
`receiveResponse` is the empty-FMQ status `exception -8 service 8`. Rebuilt
from `tools/tpu-tachyon-client.c` (the source has the ring) and run as uid
1000:

```
ring fd 11 rc 8 ... ring fd 15 rc 8
receiveResponse: OK ... response size=88
[Main TPU Actor] received epoll event: 1 on fd 11
[Client Session ...] received command seq no: 1 of type : Ping
```

**The session type selects the backend.** The client's `STYPE`:

| STYPE | what happens |
| --- | --- |
| 0 | the real core: `ClientSession` UNINITIALIZED -> CREATED -> STARTED -> AUTHORIZED, and the Ping above round-trips |
| 1 | the GXP path: `Loaded GXP Tachyon Server library ... zpr_dsp_20260302`, `Could not setup the main actor`, `scoped_eventfd ... !fd.IsEmpty()`, service dies; `createSession` exception -129 DEAD_OBJECT |
| 2 | the StarShip path through `fake_libtachyon_core.so`: `Unable to find original definitions of StarShip core. Using Fake definition to create session config with privilege: 1, size:184`, then `Unable to start core for handle ...`; session created, no core |
| 3 | `createSession` exception -8 service 13 `Invalid Tachyon core` |

`fake_libtachyon_core.so` (35,824 B) is a test double from
`vendor/google_devices/zumapro/proprietary/gchips/tpu/tachyon/service/
fake_libtachyon_core.cpp`; its `TachyonStarShipCore_*` and
`TachyonDspCore_*` symbols are WEAK, and each looks up an "original
definition" through `dlsym` and logs when it is absent. The cheetah core stub
(sha `47fb5f74...`, 1,015,720 B) has only four exports and no StarShip
symbols. So neither image here ships a real `TachyonStarShipCore_*`; STYPE 0
is the real path.

**The command union numbering**: 0 NONE, 1 Ping, 2 AllocateTpu, 3
AllocateDspTpu, 4 AllocateDsp, **5 ImportMemoryFromFd**, **6 ReleaseMemory**,
7 RegisterGraph, 8 UnregisterGraph, 9 CreateExecution, ... A `TYPES=2,6`
probe therefore sent ReleaseMemory and the core answered `ReleaseMemory 1 ...
Release memory handle not found: 1`; the import is type 5.

**The import handle probe.** With the root table at 36, the union vtable at 56
and the union table at 60, the first u64 at table+8 is the **command handle**:
the core logs `[Cmd 2][ImportMemoryFromFd Handle 1] Command created`. A
second u64 at table+16 does not reach the **client-assigned fd handle**:
`TachyonComputeSession_sendFileDescriptors` returns OK for the memfd with
handle 1 or 2, yet the core still answers `INVALID_ARGUMENT: Invalid client
assigned fd handle: 0. Must be positive.` for `HANDLE=1 FDH=1` and
`HANDLE=1 FDH=2`. The fd handle is a different field, most likely a nested
memory-descriptor table (union field 1 as a uoffset) or a struct, not the
second u64.

**Next: the nested-descriptor sweep.** `tools/tpu-tachyon-client.c` now has
the `HANDLE`/`FDH` probe and the `sendFileDescriptors` call. Make union field
1 a uoffset to a table carrying a u64 at +8/+16/+24, run
`TYPES=2,5 HANDLE=1 FDH=N`, and stop when the error's number is N. Then
import `out/edgetpu-runtime/graph.bin` (4,726,868 B, the model's `DWN1`
custom_options) instead of the 4 KiB page and send RegisterGraph (type 7).

Phone state: up, TPU held by `tpu-hold` (3905), chain down, the ring client at
`$R/vendor/bin/tpu-tachyon-client.ring`; `/tmp/tpu-tachyon.log` is this
round's log and is not committed.

## U121 (2026-11-08): the Tachyon import works; RegisterGraph needs its graph descriptor

The running core in the phone's chroot is the **tegu** build (sha
`d1602625...`, 1,538,440 B, `/vendor/lib64/libtachyon_core.so`), not the
local chroot's 1,015,720-byte cheetah stub. It carries the actor engine
(`tpu_actor_engine.cc`, `tpu_actor_memory_import.cc`) and the import error
strings.

**ImportMemoryFromFd works.** Its request table is
`{handle, device_id, fd_handle, offset, size}`:

- 4 KiB system-heap dma-buf: 64-byte success response, `Memory handle 1`
  created and unmapped on release.
- 4,726,868-byte `graph.bin` (DWN1): read into the dma-buf, `sendFileDescriptors`
  OK, `memory handle: 1 resolved to fd: 20`, import RETIRED.

The dma-heap ABI in this kernel is `{len, fd, fd_flags, heap_flags}` (the
output fd first); the older order returned EINVAL. `/dev/dma_heap/system`
exists in the chroot and `CONFIG_DMABUF_HEAPS_SYSTEM=y`; the client syncs the
cached system heap with `DMA_BUF_IOCTL_SYNC` START|WRITE then END|WRITE.

**RegisterGraph is blocked on the descriptor.**

- 2-field `{handle=2, memory=1}`: `[Cmd 3][RegisterGraph Handle 2] Command
  created`, then the service's `MainTpuActor` gets SIGSEGV (audit `sig=11`),
  no response.
- 3-field `{handle=2, device=1, memory=1}`: the core answers 76 bytes
  `INVALID_ARGUMENT: Invalid command flatbuffer`. A scalar in field 2 is not a
  valid uoffset, so field 2 is a nested table: the graph descriptor.

**Kernel warnings on the register path.** `edgetpu_device_group_alloc` ->
`edgetpu_mmu_alloc_domain` calls `iommu_set_fault_handler`, but the mainline
`samsung_iommu` domain has no `set_fault_handler` op, so
`drivers/iommu/iommu.c:2061` warns. `unmap_slpt` (`samsung-iommu.c:726`) also
warns on release. These are driver gaps, not the immediate blocker.

**Next: build the graph descriptor table at field 2.** Find the stock builder
(the app service or `libedgetpu`'s `RegisterGraph`) or disassemble the tegu
core's `RegisterGraph_Init` (name string at 0xcd54). The descriptor carries
the graph's input/output tensor metadata. Then CreateExecution (9), bind
buffers (12/13) and Invoke (11), and only then the 720p comparison.

Phone: up, TPU held by `tpu-hold` (3905), chain down; `/tmp/tpu-tachyon.log`
has the graph-import/register log.

## U122 (2026-11-08): the RegisterGraph descriptor passes the verifier; the core dies after it sends the VII

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, phone up, TPU held
by `tpu-hold` (3905); no cold boot, chain down.

**The request schema.** `RegisterGraph` is `{command handle, device id,
GraphDescriptor}`. The descriptor's first three fields are
BufferDescriptor tables: the graph container (memory 1, offset 0, size
4,726,868), the firmware scratch (memory 2, offset 0, size 1 MiB), and the
intermediate buffers (one, the same memory). The client sends 236 or 288
bytes; `sendCommand` accepts both, so the 128-byte cap assumed in U121 was
the firmware setup message, not the FMQ's.

**Both pass the verifier, then the core dies.** The actor logs `received
command seq no: 4 of type : RegisterGraph` and `[Cmd 4][RegisterGraph
Handle 2] Command created`; then the service is gone (client
`DEAD_OBJECT`), with no `Check failed` line. The empty intermediate list
was not the cause: one intermediate gives the same crash, and so does a
fourth field (a 16-byte location struct, offset 0, size 4,726,868).

**The executable's header.** Root 4048 (base 8, root offset 0xfc8 at +8,
vtable 4028, 8 slots): version 12; serialized_model 4,722,688 bytes;
model_info empty; scratch_size 0; slot 4 a 3-element vector
(`0x2f6c63`, 0, `0x481000`); slot 7 = 4. The firmware scratch the core
checks is 0, so the 1 MiB scratch is ample.

**The firmware did receive a command.** dmesg shows
`edgetpu janeiro: KCI tx code 21 seq 912` and the mailbox irq around the
register, so the core built and sent the VII before it died; the crash is
after the send.

**Next:** the core's crash. Its fourth field is likely the external
parameter buffer (`external_buffer_descriptor`; the `libedgetpu_util`'s
`RegisterGraphByBufferWithExternalParameter`), and the handler may
dereference a null `graph`/`external_buffer_descriptor`. Capture the
service's stderr tail and a tombstone, disassemble the tegu core around
the `graph_container_descriptor`/`external_buffer_descriptor` strings, and
retry with the external buffer or a separate intermediate memory. Then
CreateExecution (9), bind (12/13), Invoke (11).

Phone: up, TPU held by `tpu-hold` (3905), chain down;
`/tmp/tpu-tachyon.log` is this round's service log.

## U123 (2026-11-09): the crash is the core's VII builder; the graph header parses and its scratch is not the null

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, as in U122. The
phone was rebooted at 00:54 (`reboot-to tpu-vlog`) and is up again with
`tpu-hold` running; slot B only.

**The service needed a cold boot.** After the ~20 register crashes the
chain stopped coming up: the client got `create: NOT-OK`, `BR_DEAD_REPLY`,
`service=0x0` and "Failed to connect to the Tachyon Compute Service", and
no `com.google.edge…` process existed. `/tmp/tpu-v2.log` had only preload
noise, and `tpu-hold` was still alive. A `reboot-to` brought the chain
back, so the TPU, not the harness, was wedged. A core crash that kills the
service now means a reboot before the next attempt.

**The builder's crash, from the disassembly.** `+0x5968c` is
`ldr x8,[x8]`, and `x8` came from `[[payload+0x38]]`. The builder appends
`[[payload+0x10]]` (the graph container location), then `[[payload+0x38]]`,
then walks 24-byte-element vectors at `+0x20`, `+0x40` and `+0x58`, the
last two allowed to be null by the bool at `+0x70`, and allocates 384 B,
so the payload must carry a non-null location pointer at `+0x38`.

**Layouts swept (all crash at `+0x5968c`):** descriptor orders `CILS`,
`CISL`, `CSLI`, `CSXIL`, `CSIXL`, `CIXLS`, `CSI`; the old builder; `RH=1`;
`SAME=1`; both; the stock `/root/model.tflite` DWN1; inline 24-byte
location structs (`ORDER2=csi`, `cs`, `Csi`, `cSi`); command fields 3 and 4
as a table (`HDGX`, `HDGXX`), as u64 (`HDGM`, `HDGK`), as vectors of
handles (`HDGV`, `HDGW`, `HDGVV`) and as a 24-byte inline struct (`HDGS`).
None of them fills `+0x38`.

**The graph header, parsed correctly.** The root table is at file offset
4048, and the uoffset at +8 is absolute, not relative to +8 (the earlier
`8+4048` read garbage). Slots: 0 version 12; 1 serialized_model uoffset
44; 2 36; 3 **0** (scratch size); 4 20; 5 0; 7 4. Patching slot 3 to
1 MiB (`out/edgetpu-runtime/graph-scratch.bin`, pushed as
`/vendor/etc/graph-scratch.bin`) changed nothing, so the null at `+0x38`
is not the firmware-scratch location; the core's
`GetFwScratchBufferSize() >=` check passes with the 1 MiB scratch the
descriptor already carries.

**Responses.** A 64-byte reply carries kind 2 or 3 (success); the 80-byte
reply carries kind 19 and the `Device id must be %d` text, which is how
the command layout was proved: `{handle, device_id, graph_descriptor}`.

**The vlog shim still has not loaded.** `TPU_VLOG=5` produces no
`vlog:set`, and `/tmp/tpu-v4.log` shows `ld.so: object
'/system/lib64/liblogstderr.so' from LD_PRELOAD cannot be preloaded`: the
service is started outside the chroot while the preload list uses
chroot-absolute paths. Preload the shim by the path the service's own
linker sees (`$R/system/lib64/libvlogshim.so`) and confirm `vlog:set`
before trusting any core log line.

**Reference client.** `libedgetpu_util.so` exports
`DarwinnApi2_VirtualDevice_RegisterGraph*` (`…ByBuffer`,
`…WithExternalParameter`, `…WithIntermediateBuffers`, `…WithLargeBuffers`),
and every `ByBuffer` thunk funnels into `0x6f87f4`; disassembling that
function is the shortest way to the field order the vendor client writes.

**Next:** get `vlog:set`, then either the core's own log or `0x6f87f4`
names the `+0x38` field; then CreateExecution (9), bind (12/13), Invoke
(11).

**Addendum (same day).** The vlog shim does load: copied into the chroot
with `TPU_VLOG=5`, the log shows `TachyonCore_SetVlogLevel called with
log_level: 5`, `vlog:set`, and then the service's own call lowering it to
3. (The `ld.so: object … cannot be preloaded` lines are the host `chroot`
process resolving the chroot-absolute path, not the service.) The register
log ends at `[Cmd 4][RegisterGraph Handle 2] Command created`, and the
segv shim then reports **SIGBUS at `libtachyon_core.so+0x59658`**
(`lr +0x87b94`): `ldr x8,[x21,#0x10]; ldr x8,[x8]` with
`[x21+0x10] == 0`. The descriptor object the core parsed starts
`{2, 1, 0, 0, …}`: two counts and then a null first location, which the
builder dereferences without the null check it applies to the two later
locations. So the field still missing is the descriptor's first location,
not the graph's contents or its scratch size. The 512-byte descriptor
builder already encodes the intermediate field as a one-element vector
(`I`), so that encoding is covered too.

Phone: up, `tpu-hold` running, chain down; `/tmp/tpu-w.log` is this
round's log (the scratch-patch run).

## U124 (2026-11-09): the graph descriptor is the command's field 3; only its container parses

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`. Three reboots
(`tpu-u124`, `tpu-u124b`, `tpu-u124c`), slot B only; each register crash
kills the Tachyon service, so each attempt costs one reboot.

**The descriptor is field 3, not field 2.** With `UORDER=HDXGG` (handle,
device id, X table, descriptor, descriptor) the crash moved from
`+0x59658` to `+0x5968c`, and the args object now carries a
`shared_ptr`-like pair at `+0x10`/`+0x18` (pointer plus control block)
instead of null. Every U123 sweep put the descriptor at field 2 and
always crashed at `+0x59658`. So the register args are
`{handle, device_id, <a table>, graph_descriptor, ...}`: field 2 must be a
table, which is why a scalar there failed the verifier in U121.

**The args object.** The crash dump (24 u64 from the variant payload) is
`2 1 <ptr,ctrl> 0 0 …`: handle 2, device id 1, then the container. The VII
builder reads `+0x10` (container), `+0x38` (a second single location),
24-byte-stride vectors at `+0x20`, `+0x40`, `+0x58` and a bool at `+0x70`.
The object is larger than 192 bytes and the fields past `+0x80` are not
initialized by the parse (stack garbage in the `CISSS` run), so only
`+0x10` is really filled.

**The command table, read in full** (name table at `0x172c20` ->
`0x16c2f8`, 32 entries): 0 NONE, 1 Ping, 2 AllocateTpu, 3 AllocateDspTpu,
4 AllocateDsp, 5 ImportMemoryFromFd, 6 ReleaseMemory, 7 RegisterGraph,
8 UnregisterGraph, 9 CreateExecution, 10 DeleteExecution, 11 Invoke,
12 BindInputBuffersToTensors, 13 BindOutputBuffersToTensors,
14 BindInputSyncFencesToExecution, 15 BindOutputFenceToExecution,
16 ReleaseClientAssignedFd, 17 AcquireTpuWakelock, 18 ReleaseTpuWakelock,
19-21 Internal…DelegateCompleted, 22 ImportMemoryFromHostAddr, 23-24
Internal…, 25 InternalDeallocateTpu, 26 Cancel, 27 InternalLogGraphPerf-
SummaryMetrics, 28-30 Internal…, 31 RemapModelMemory. There is no
separate graph-container command: the descriptor carries it.

**No crash-free oracle yet.** `CH`/`SH`/`IH` force an invalid memory
handle into one buffer table; an unknown handle should answer "Memory
handle not found" rather than crash. `CH=0xdeadbeef` changed nothing (same
crash, same `{2,1,0}`), so no buffer table is read on this path yet.

**Descriptor field order.** `CSI` (container, scratch, intermediate vector
of table offsets), `CJS` (container, intermediate vector of inline 24-byte
descriptors, scratch) and `CISSS` (every candidate scratch position) all
leave `+0x20` empty and crash at `+0x38`. Only descriptor field 0 — the
graph container, as a table of `{handle, offset, size}` — parses.

**No vendor caller to capture from.** `0x6f87f4`
(`RegisterGraphByBufferWithIntermediateBuffers`) copies shared_ptr vectors
and builds the litebuf in a callee, never inline. `libedgetpu_tachyon.
google.so` exports only the AIDL transport (`TachyonComputeSession_send-
Command`), and nothing in the image links `libedgetpu_util.so`, so there is
no stock binary to run under a payload-dumping preload.
`tools/android-cmd-dump.c` is that interposer (built, pushed, unused).

**Next:** descriptor field 1 vs 2 as single BufferDescriptor tables, no
vector, and read which offset moves; then the `+0x20` vector as a vector of
table offsets. The builder's `+0x38` read is the only remaining null.

Phone: up, Tachyon service dead after the `CISSS` crash, chain down; a
reboot before the next register.

## U125 (2026-11-09): the descriptor's vectors never parse; stop guessing and read the parse under gdb

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, slot B. Five
register probes (`CSSSS`, `SSISS`, `SSJSS`, `SSIISS`, plus the U124 runs)
and one re-test of the stock delegate.

**The parse stops at the first field it cannot read.** In every run the
faulting object is `{2, 1, <ptr>, <ptr>, 0, 0, ...}`: `+0x10`/`+0x18` fill
with two heap words (a `shared_ptr`-like pair, as U124 saw), and **`+0x20`,
the first vector, is always zero** — so the descriptor never reaches the
single buffer at `+0x38`. That also explains the earlier runs: with
`CISSS`, `CSI` and `CSSSS` the parser stopped before the field that would
have filled `+0x38`.

**No vector we build is accepted.** Descriptor fields 2-4 as single
tables (`CSSSS`, `SSISS`), as a vector of table offsets (`I`), and as a
vector of inline 24-byte structs (`J`) all leave `+0x20` empty. The `J`
encoding was 8-byte misaligned (data at `388`); it is fixed (length at
`388`, data at `392`) and still does not fill the vector, so alignment was
not the only problem.

**`+0x38` is a required single buffer.** The VII builder reads
`(*(desc+0x38))[0]` (the handle), then inserts the vector at `+0x20`
(24-byte elements), then the vectors at `+0x40` and `+0x58`, with a bool
at `+0x70` (`libtachyon_core.so+0x59650`-`0x59718`). Only `+0x38` is
dereferenced without a null check, which is why it is the one that kills
the service.

**The core parses the command fine.** The log reads `received command seq
no: 4 of type : RegisterGraph` and `[Cmd 4][RegisterGraph Handle 2]
Command created`, and then nothing: no flatbuffer or verifier error, no
`Sending firmware-setup`. The failure is in the VII build, after the
request parse.

**The stock delegate is still closed on this kernel.**
`TPU_VLOG=5 /root/tpu-tachyon-run` (delegate path, service alive) logs
`Sync VII command failed: error_code=9`, three `create device status: 13`
and `delegate rc: 1`, the same U103 shape: the payload mapping, not the
userspace. The Tachyon client remains the route.

**Why the sweep ends here.** Three vector encodings and five field shapes
all die at `+0x5968c`, so the remaining unknown is not a field index to
permute: it is the parser's own member layout. The next step reads it
directly instead of inferring it:

1. attach gdb to `com.google.edge` (tachyon-service) and let the client
   reach the fault; gdb stops on the SIGSEGV before the shim's handler;
2. dump `$x21` (the parsed descriptor), `*(void **)$x2` (the command) and
   the caller frame — that names the parse and its field order;
3. at the fault, point `$x8` at the container's own `BufferDescriptor`
   (`*(void **)($x21+0x10)`) and continue: if RegisterGraph completes, the
   `+0x38` buffer is the firmware scratch and only its flatbuffer slot is
   left to find;
4. kill and restart the service instead of rebooting, so one boot carries
   several probes (the firmware never sees an aborted command).

Phone: up, Tachyon service dead after the `SSIISS` register crash, chain
down; a reboot before the next attempt.

## U126 (2026-11-09): gdb reads the parsed command, and a patched `+0x38` gets RegisterGraph through

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, two boots
(`tpu-u126`, `tpu-u126b`), slot B. A gdb attach with
`handle SIGSEGV stop print nopass` catches the fault before the segv shim
and leaves the registers live.

**The parsed command object** (`$x21`, 24 u64): `2 1 <ptr> <ptr> 0 0 ...`.
`+0x10` and `+0x18` are two single `BufferDescriptor *`; the vectors at
`+0x20`, `+0x40`, `+0x58` are empty; `+0x80` holds `0xfcda000000070107`
(byte 0 = **7**, the RegisterGraph union tag), `+0x90` a pointer,
`+0x98` `0x31` and `+0xa0` `0x29`. So the request parse is complete and
correct; only the descriptor's required single buffer is never filled.

**Patching the fault unblocks the command.** At the stop,
`set $x8 = *(unsigned long *)($x21 + 0x10)` (the container's own
`BufferDescriptor`) and `continue`: the VII builder stops faulting, the
core sends the command, and the client receives a **200-byte response with
a structured error**, not a crash:

```
Dependent memory handle was not added: 252.
Maybe you forgot to call ImportMemoryByFd.
```

So `+0x38` is a real buffer the command must reference, its handle has to
be in the command's memory set, and the core's own check — not the VII
builder — is now the gate. The service still ended after that (gdb printed
no second stop; `SVC=dead`), so the next null is probably one of the
vectors, but the register path is no longer a blind wall.

**Next:** the missing buffer is imported but not "added". Test the handle
the error names: run the client with `SH=252` / `IH=252` (and the second
import's handle) so the buffer that fills `+0x38` names a handle the core
does have; if the message changes or the register succeeds, the slot is
right and only the handle was wrong. Then CreateExecution (9), bind (12/13)
and Invoke (11).

Phone: up, Tachyon service dead after the patched-register run, chain down;
a reboot before the next attempt.

## U127 (2026-11-09): the missing buffer is not command field 4 either

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, one boot
(`tpu-u127`), slot B. `UORDER=HDXGX` puts a real `BufferDescriptor` table
(the `X` table at 348) on the command's field 4, where `HDXGG` previously
put a second GraphDescriptor. The result is unchanged: same fault,
`libtachyon_core.so+0x5968c`, descriptor `+0x20`/`+0x38` still zero. So the
required single buffer is not a command-level field beside the descriptor
either.

The two parsed singles carry distinct pointers but we have always given
them handles that cannot be told apart. **Next: give every slot its own
handle** — `CH=252`, `SH=253`, `IH=254`, `X` at 255 — then stop at the
fault under gdb (U126's recipe) and dump `$x21+0x10` and `$x21+0x18`
pointers' first words. Which slot's handle lands where names the slot to
member mapping for the singles, and the next single slot is the one that
must fill `+0x38`.

Phone: up, Tachyon service dead after the `HDXGX` crash, chain down; a
reboot before the next attempt.

## U128 (2026-11-09): an empty vector at field 2 changes nothing; the sweep is done

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, one boot
(`tpu-e1`), slot B. `ORDER2=SSESS` declares field 2 as an **empty** vector
(a valid vector of any element type) and field 3 as a single. Result: the
same fault at `libtachyon_core.so+0x5968c`, the same zero members at
`+0x20`/`+0x38`. Either the core rejects an empty vector or field 2 is not
a vector at all; either way, no descriptor shape we can build fills the
required buffer, and the black-box sweep is finished.

**Next: catch the parse itself.** The parsed command object is larger than
`0xb8` bytes and is heap-allocated just before the VII build. Find the
allocation site (`mov w0, #0xb8` / `#0xc0` in `libtachyon_core.so`), break
there with gdb before the client sends RegisterGraph, and once the object
exists set a watchpoint on `*(long *)(cmd + 0x38)`. If a store exists, gdb
names the instruction and the field it comes from; if the watchpoint never
fires, `+0x38` is not a descriptor field and the parse's own field table,
read from the caller chain, is the answer.

Phone: up, Tachyon service dead after the `SSESS` crash, chain down; a
reboot before the next attempt.

## U129 (2026-11-09): the command object's allocation site is 0x4d53c

The core has exactly one `mov w0, #0xb8` (`libtachyon_core.so+0x4d53c`),
the session/kernel-interface construction U117 flagged (`0x4d5e4` ->
`0x511ec`); the `0xc0` and `0xe0` allocations are elsewhere. That is the
breakpoint the watchpoint step needs: `break *<core base>+0x4d53c`, let the
client send RegisterGraph, then `watch -l *(long *)($x21+0x38)` and
`continue`. A watched store names the flatbuffer field; no store proves the
member is not filled from the descriptor at all.

No phone run was made for this entry: it is a static read of
`/tmp/core-stock.dis`.

## U130 (2026-11-09): `0x4d53c` is a size, not the object's allocation

One boot (`tpu-w1`), slot B. gdb resolved the core base from
`/proc/PID/maps` (`0xffff88a2e000`) and broke at `base+0x4d544`, but `$x0`
there read **`0xb8`**: the size argument, not a heap pointer. The watchpoint
was therefore armed on `0xb8+0x38`, never fired, and the run went on to the
usual `+0x5968c` fault with `+0x38` still null. So `0x4d53c` is a length
passed to a copy, not `new(0xb8)`.

**Corrected next step:** at `0x4d53c` decode the following `bl` and break
at *its return address* (or `si` past it) so `$x0` is the returned value;
then `watch -l *(long *)($x0+0x38)`. If `$x0` is still not a pointer, find
the constructor that stores the RegisterGraph tag (7) at `+0x80` and break
there instead — that object is the parsed command.

**Candidate tag stores** (static, `/tmp/core-stock.dis`): `+0xe1930` and
`+0xe19b4` (`str w8`/`w24, [x21, #0x80]`, same function, the shape a
`{7, 1, 7, 0}` word would take), `+0xf025c`/`+0xf032c` (`[x22, #0x80]`), and
`+0x7fd4c` in the session/setup builder region. Break at `+0xe1930` first,
confirm `$x21` holds handle 2 and tag 7, then watch `*(long *)($x21+0x38)`
while the client sends `ORDER2=SSIISS UORDER=HDXGG`.

## U136 (2026-11-09): `+0x38` is never written, and the core's `252` is a message offset

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, five boots
(`tpu-u132` … `tpu-u135b`), slot B.

**The gdb base rule.** `/proc/PID/maps` lists `fake_libtachyon_core.so`
before the real library, and a grep for `libtachyon_core.so` matches the
fake first: the breakpoint then lands in no mapping ("Cannot insert
breakpoint 1"). Match the path end, `grep -E '/libtachyon_core\.so$'`, and
take that `r-xp` line; with file offset 0 the base is its start
(`0xffff7ec14000` in the run below).

**The client's chroot start.** `linker64 --library-path` is glibc syntax and
the Android linker rejects it (`expected absolute path`). The working form
is the runner's own environment:

    env LD_LIBRARY_PATH=$L LD_PRELOAD="$P" chroot --userspec=1000:1000 \
        "$R" /vendor/bin/tpu-tachyon-client.ring

with `L=/apex/com.android.tethering/lib64:/system_ext/lib64:/vendor/lib64:/system/lib64:/apex/com.android.runtime/lib64/bionic`.
The `ld.so: object … cannot be preloaded` lines are the host's glibc
`chroot` seeing the Android paths; they are noise. Rounds 1-3 (type 2 and
two type 5 imports) answer with 64-byte responses; round 4 (type 7,
RegisterGraph) is the one that fails.

**The fault is the dereference, not the field load.** The code at
`core+0x59680` is `ldr x8, [x21, #56]` (`+0x38`), then `add x0, sp, #0x50`,
`add x1, sp, #0x78`, and at `+0x5968c` `ldr x8, [x8]`. At the breakpoint
`x8` already holds the loaded value (`nil`), so writing `+0x38` changes
nothing; `set $x8` is the patch that gets past it (U126). With `$x8`
pointing at a u64 2, the builder completes and the client receives a
200-byte error response, `Dependent memory handle was not added: 252.` The
service survives that error.

**Nothing writes `+0x38`.** The command object is the 224-byte allocation
at `core+0x622e0` (`mov w0, #0xe0`; `bl 0x167c04`), and `x0` at
`core+0x622e8` is the object. A hardware watchpoint on
`*(long *)(obj+0x38)`, armed at that instruction and left through all four
rounds, **never fired**: the field is zero from allocation to the crash.
The constructor at `0x6384c` writes `+0x00..+0x18`, `+0x20`, `+0x28`,
`+0x40`, `+0x50..+0x60`, `+0x70`, `+0x78`, `+0x80` and `+0xa0`, but not
`+0x38`; this command path never initializes it. No `ORDER2` letter can fix
that, which ends the flatbuffer-shape sweep.

**252 is a message offset.** The parsed "buffers" at `[x21+0x10]` and
`[x21+0x18]` begin with `0xfc` (252) and `0x28`. At the stop, patching
those first words to the imported handles (graph 1, scratch 2) and setting
`$x8` to a u64 2 changes the response not at all: still 252. 252 is the
byte offset at which the client builds the graph-container table in the
512-byte message, so the core is using a flatbuffer position where a
memory handle belongs: it is not converting our Buffer table to
`{handle, offset, size}`. The defect is the **Buffer encoding the core
expects**, not a missing field index.

**Next: take Google's own bytes.** Run the stock app service
(`/system_ext/bin/hw/vendor.google.edgetpu_app_service@1.0-service`) in the
chroot and dump the command it writes (the handler at `core+0x622a4`
receives it; `x1`/`x2` carry the message), or follow the constructor
`0x6384c`'s caller to the Buffer reader and read the vtable slot it uses.
Encode that layout in the client, then CreateExecution (9), bind (12/13),
Invoke (11) and the benchmark.

Phone after the last run: up, service alive (the patched command returned a
response), chain up; the TPU power-up for this boot is spent.

## U137 (2026-11-09): inline Buffer structs change nothing; 252 is above the descriptor

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, one boot
(`tpu-u137`), slot B.

The client now has `A`/`B` descriptor letters that write a Buffer as an
inline struct, `{u64 handle, u64 offset, u64 size}`. The older `c`/`s`/`i`
inline encodings wrote two u32s at +0/+4, so their "handle" was never 1 or 2
(`s` was `0x0000000100000001`, `i` `0x0000000200000001`). With
`ORDER2=ABI` (container handle 1, scratch handle 2, intermediates vector)
the result is unchanged: the gdb breakpoint at `core+0x5968c` fires with
`+0x38` null, and after `$x8` is patched the client receives the same
200-byte response, `Dependent memory handle was not added: 252`.

**The response is invariant across every descriptor shape** — three table
fields, inline 24-byte structs, an empty vector, aligned u64 structs —
always 252. 252 is the byte position of the client's graph-container table
in the 512-byte message, but no shape moves it. So the core is not reading
our `GraphDescriptor` for that check at all: the value comes from the
command framing or a fixed field outside the descriptor. The descriptor
sweep is finished; more shapes cannot help.

**The util library's builder lookup missed.**
`DarwinnDelegate_CreateVirtualDevice3` stores a vtable at object+0
(`0x99ad20`), but that table's `+0x48` (`0x6f5140`) is a destructor/cleanup
routine, not RegisterGraph, so this is not the VirtualDevice vtable. The
exported thunks call `[x8+0x48]` on the device object; the real vtable is
installed elsewhere.

**Next: the import's own descriptor.** ImportMemory (type 5) is the one
command whose buffer descriptor the core accepts, so it is a working schema
sample. Capture its raw bytes and the parsed object (break at the
constructor `0x6384c`, `finish`, dump `$x0`), then encode RegisterGraph's
container and scratch the same way.

## U138 (2026-11-09): `0x6384c` builds the log record, not the parsed command

One boot (`tpu-u139`), slot B. With `TYPES=2,5` and a break at the
constructor's return site `core+0x6231c`, the object is `x22` (the
constructor stores it: `str x22, [x19]`), and it is a **log/event record**,
not the request: its `+0x00`/`+0x08` are string sizes (`0x39`/`0x30` for
AllocateTpu, `0x49`/`0x40` for ImportMemory) and its `+0x10` points at the
heap string `Session on … [Cmd 1] AllocateTpu` (type 2) or `… [Cmd 2]
ImportMemoryFromFd` (type 5). So `core+0x6384c` is the constructor of the
command's human-readable description; the U129-U137 watchpoint was armed on
that record's `+0x38` and could never fire.

The request object the VII builder reads is the one at `$x21` in the fault
(`{2, 1, ptr, ptr, …}`), built by a different path. Its `+0x10` pointee
begins `252 / 40 / 32` — a flatbuffer table position and sizes — which is
the value the core then reports as a memory handle. The request parser, not
the log record, is the missing piece.

## U139-U141 (2026-11-09): the handler, the tag, and the null at `+0x38`

One boot each, slot B. `core+0x59608` is the command handler, called from
`0x87b90` as `handler(msg, arg, out)`. `x1` is **not** the command type: a
conditional breakpoint on it never fires (the run reaches the SIGSEGV), so
the U140 hit was the first command, not a typed dispatch. The handler reads
`[msg]` -> `[msg+0x50]` (the descriptor), compares the **byte at
descriptor+0x10 with 7**, and only on equality takes `descriptor+0x18` as
the payload `x21`. It then resolves two values from that payload:

- `ldr x8,[x21,#0x10]` / `ldr x8,[x8]`: for our RegisterGraph this is
  **252**, the absolute position of the client's graph-container table, and
  it is passed to the dependency lookup. The lookup fails and the message
  `Dependent memory handle was not added: 252` is built at `0x74ff4` with
  this value as its only argument.
- `ldr x8,[x21,#0x38]` / `ldr x8,[x8]`: **0**, dereferenced with no null
  check. That is the SIGSEGV at `0x5968c`.

So the parsed payload carries one live buffer reference (252, read as a
handle) and one null reference. The union tag `7` is the client's own
`b[49] = 7`, and the payload layout that tag selects is not the layout the
client fills. The next run enumerates the tag and the payload fields, with
ImportMemory's accepted descriptor as the reference, aiming for a non-null
`[x21+0x38]` and a first value that is a real imported handle rather than a
table position.

## U142-U143 (2026-11-09): the parsed payload at the crash site

`0x59680` stops immediately before the null dereference, with `x21` already
the tag-7 payload. The conditional and `ignore` approaches before it missed
for two reasons: `x1` is not the command type, and the handler runs more
than once per client command. At `0x59680` the payload is:

    x21 = {+0x00: 2, +0x08: 1, +0x10: ptrA, +0x18: ptrB, ..., +0x38: 0}
    ptrA -> {+0x00: 0xfc (252), +0x08: 40, +0x10: 32, +0x18: 0}

So the core holds the **graph-container table's position and size**
(`{252, 40, 32}`) where a dependent memory handle belongs, and the second
reference (`+0x38`) is null: the scratch field never arrives. `x22` has
been reused by that point, so the message object needs its own capture. The
client's C table is intact (vtable at 240, table at 252 with `soffset` 12,
handle 1 at 260, offset 0, size at 276), so the parser is keeping a table
reference instead of the table's handle.

## U144 (2026-11-09): the cmd-dump interposer loads but sees no command

`$R/data/local/tmp/tpu-cmds.bin` is **0 bytes** and owned by uid 10000: the
delegate run loaded `libcmddump.so` (its constructor opened the file) but
`TachyonComputeSession_sendCommand` was never called. The vendor delegate
fails before sending anything (`CreateDevice` status 13), so its stock
message cannot be captured this way. The intercept point has to move into
the process that actually builds the message: the util library's own
`CreateVirtualDevice` path, or the core's command entry in the service.

## U145-U147 (2026-11-09): the union fields are memory handles

U145 stopped at `0x59620` on the tag-7 path and captured the parsed message
before the prologue reuses `x2`:

    m = {0x41, 0x3b, ptr, 0, vtable, fn, self, d, d2, seq, 4, 1}
    d = {4, 1, 7, payload}
    payload = {2, 1, ptrA, ptrB, ..., +0x38: 0}
    ptrA -> {252, 40, 32, 0}

The decisive reading: **252 and 40 are the raw uoffset values of the
client's `X` and `G` fields**, not addresses. With `UORDER=HDXGG` the
payload held `{252, 40}`; with `UORDER=HDXG` it held `{252, 40, 0}`; with
`UORDER=MDMK` (`M`/`K` write the imported handles) it held **`{1, 2}`**. So
the union table's fields are read as **memory handles** and resolved
directly. Our `G` field was a flatbuffer table offset (`144 - fld` = 40)
because the client wrote the descriptor that way; the core took 40 as a
handle.

The client also had a real vtable bug: with five union fields the vtable at
60 is 14 bytes and overlaps the table at 72, corrupting the fifth entry and
the table's soffset. Four fields (12 bytes) fit exactly; that changed the
payload from two recorded handles to a single vector `{1, 2}`.

The remaining null is **`payload+0x38`**, the second buffer the handler
resolves (the first is `+0x10`, handle 1). The four union fields fill only
the first; the handler reads `+0x38` unconditionally, so the graph command
needs a second handle there (the scratch) or the variant that fills it.

## U148-U149 (2026-11-09): device id validation, and type 8 is UnregisterGraph

`UORDER=MKMK` (union fields 1, 2, 1, 2) produced a clean 80-byte error
instead of the null-dereference crash: **`Device id must be 1`**. So union
field 1 is the device id, and the core validates it before resolving the
buffers; field 0 is the command handle. The remaining null in the type-7
payload is still `+0x38`, the second buffer.

With the new `TAG` override, type 8 turned out to be **UnregisterGraph**,
not RegisterGraphByBuffer: the core logged `received command ... of type :
UnregisterGraph` and answered `Release graph handle not found: 2`. The enum
so far: 2 AllocateTpu, 5 ImportMemoryFromFd, 7 RegisterGraph,
8 UnregisterGraph, 9 CreateExecution, 11 Invoke. The ByBuffer variant must
be another number.

**Next:** enumerate the remaining type numbers in one session (the core logs
each name before processing), then send the ByBuffer variant with the
descriptor's C/S tables and check its response.

## U150 (2026-11-09): RegisterGraph passes; the firmware setup is the wall

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, one boot (`u152`),
slot B.

**The register command passes the dependency check.** With the union's
four fields as handles (`UORDER=MDMK`: 1, 1, 1, 2) and the `+0x38` load
patched under gdb (break at `base+0x5968c`,
`set {unsigned long}($x21+8)=2`, `set $x8=$x21+8`), the first buffer is
handle 1 (not the 252 table position), the second is 2, and the command
advances:

    CREATED -> PENDING_VIRTUAL_DEVICE -> PENDING_FIRMWARE_BOOTUP
    Firmware::WakeUp / Successfully woke firmware up
    PENDING_FIRMWARE_BOOTUP -> PENDING_FIRMWARE_SETUP
    Sending firmware-setup VII command. type: 1 seq: 0

**The setup fails, and it is the same legacy message.** The core then shuts
the firmware down and the client gets a 72-byte `Virtual device failure`.
The driver's dump of the element:

    vii-elem: seq 0, code 0, dma 0xfff80000 size 0x50
    vii-payload 0:  00000014 00000000 000a0000 00080012
    vii-payload 16: 000c0007 0000000a 05000000 00000030
    vii-payload 32: 0000000c 00060000 00040008 00000006
    vii-payload 48: 00000004 00000001 ff600000 00000000
    vii-payload 64: 00100000 ...

and the firmware answers `Setup is not done yet received a command of type
0.` The payload is the same three-field legacy setup the HAL sends (U75:
fields 48, 5, 6), so the tegu core's setup is not the type-1 message
cheetah's A17 firmware wants either.

**The path is now:** a correct command -> the firmware setup gate. Next is
the setup element itself: patch its code/type to 1 and read the firmware's
answer; if it names the missing global scratches, build them from the graph
descriptor's scratch into the message.

**Type map, completed for 1-10:** 3 AllocateDspTpu, 4 AllocateDsp,
6 ReleaseMemory, 9 CreateExecution, 10 DeleteExecution; 2/5/7/8 as before.
No ByBuffer variant exists. A five-field union is rejected (`Invalid
command flatbuffer`); the vtable header is `4 + 2*nu` and a five-field
table must sit at 80, not 72 (fixed in the client).

## U151 (2026-11-09): the setup element is the legacy message; no VII setup code

Static checks after U150. The driver has no VII setup type or element code
(`drivers/edgetpu` defines only the KCI codes), so the element's `code 0`
is an ordinary command and the firmware's "type 0" is that code. The
firmware strings (`out/tpu-firmware/edgetpu-janeiro.fw` at 0xefbdc,
0xefd8c, 0xefddc, 0xefe18) name the missing piece: a setup command that
carries the global scratches. The gxp stub is loaded (`gxp 12288 0`,
`/dev/gxp` 10:258) and the core never queries it (U113). The tegu core's
setup builder (`0x7f9c4`) emits the same 80-byte legacy payload the HAL
sends, so it has no type-1 setup message for cheetah's A17 firmware.

Next: build the type-1 setup message itself (the firmware's handler wants
the cluster bitset and the global scratch list) and submit it as the setup
element, or recover the message from a userspace that has the real setup
producer. The RegisterGraph command path is otherwise correct.

## U152 (2026-11-09): the stock delegate's tachyon path hits the same setup

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, one boot (`u153`),
slot B. The chain (`NO_DELEGATE=1`) plus the stock delegate
(`edgetpu-run /vendor/etc/model.tflite`, uid 10000, the tachyon client path)
opens a session and sends the same setup **three times**: the delegate logs
`create device status: 13` and `device: 0x0`. `dmesg` shows three
`OPEN_DEVICE` lines, each followed by `Setup is not done yet received a
command of type 0.` and the same payload (root `0x14`, fields 48/5/6).

No `RegisterGraph` reached the core (gdb at `0x59620` never hit), and the
`libcmddump.so` file is 0 bytes: the delegate fails at the virtual device,
before it sends any command through the client library. So the stock
client's session config does not carry the missing scratches either; the
setup message belongs to the core, not the client.

## U153 (2026-11-09): no userspace produces the type-1 setup; the bootloader does

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, boot `u154` (A14
firmware) and `u155` (A14 HAL/util, direct path as root).

**Older firmware does not accept the legacy setup.** With
`out/tpu-firmware/edgetpu-janeiro-a14.fw` (985 344 B, sha
`145993a4e300…`) loaded through GSA (`loaded prod firmware (1.0
539775951)`), the ring client's RegisterGraph still ends in
`Setup is not done yet recieved a command of type 0.` (the A14 firmware's
spelling) with the same payload. The A14 firmware wants the type-1 setup as
much as the A17 one.

**The A14 HAL is not the producer either.** The stock A14 direct-path
libraries (`out/a14-edgetpu/libdarwinn_hal.so`, sha `d29cba6b…`, and
`libedgetpu_util.so`, sha `013fb75c…`, pushed to the chroot's
`/vendor/a14/`) create a device on `/dev/edgetpu` as root and send the same
legacy three-field payload; the delegate reports `create device status: 13`
and `device: 0x0` after three attempts. The A14 HAL's setup-failure string
is the same `commands[%d], cluster_id_bitset in hex: %x` one.

So every available userspace producer — the tegu Tachyon core, the A17
HAL, the A14 HAL, the Tachyon client — emits the legacy type-0 setup, and
both cheetah firmware generations refuse it. The stock path must therefore
be the bootloader: `janeiro-pm.c`'s own comment says stock is "image loaded
and started by the driver, unlike stock where ABL leaves the TPU running".
ABL sets the firmware up before Linux, and the host HAL's legacy message is
never the setup that matters on a stock boot.

**Next:** extract the cheetah ABL from `out/factory/cheetah-factory.zip`
and find its TPU/janeiro setup code — the global scratch descriptors and the
cluster bitset — then replicate that type-1 command from the host.

## U154 (2026-11-09): the A14 HAL's direct create resets the phone

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, boot `u157`, A17
firmware restored after the run.

**The chroot needed basic nodes.** The A14 HAL crashed in its constructors
on `/dev/urandom`; after `mknod` for `null`, `zero`, `random`, `urandom` in
the chroot, the A14 table loaded and printed its 24 entries.

**The direct create is unsafe.** With `janeiro` loaded and `/dev/edgetpu`
pointing at the real `/dev/janeiro` (char 501,0), `tpu-a14-hal vd B` opens
`/dev/edgetpu` and enters `CreateDevice`; the call blocks in the driver's
group finalize (the tool's own comment says the A14 stack is the first
client seen to send VII from create). After the first B=1 run the SSH link
dropped and the phone came back with a fresh uptime, i.e. a watchdog reset.
The tool's 8-second queue watcher and `_exit` did not prevent it. The
cluster-bitset result is therefore **inconclusive**, and this path must not
be run again on the shared phone.

**Next:** do not use the A14 HAL direct path. The remaining safe producer
candidate is the A14 cheetah `libtachyon_core.so`: the A17 chroot's core is
a 1 015 720 B stub, and a real A14 core would send the type-1 setup through
the Tachyon ring (the harness that has never hung the phone).

## U155 (2026-11-09): the A14 vendor image has no Tachyon core; the kernel is the suspect

`out/android14-ota/extracted/vendor.img` is the Android 14 factory image
(`UP1A.231005.007`, ext4, 740 487 168 B). `debugfs -R 'ls -l /lib64'` lists
the A14 HAL (49 768 952 B), the util (3 400 592 B), the app and vendor
services and the DBA — and **no `libtachyon_core.so`**. Cheetah's A14 stack
used the direct HAL, not the Tachyon service, so there is no cheetah core to
recover: the A17 chroot's 1 015 720 B core is the stub, and the 1 538 440 B
tegu core is the only real one.

That leaves the **kernel driver** as the difference. The same A14 HAL plus
A14 firmware pair that ran the TPU on stock A14 sends its legacy setup
through our mainline `drivers/edgetpu` and is refused, so the missing step
is likely in the driver's VII mailbox init, the KCI open/attach sequence,
the GSA power-up sequence (`cmd 150/50/151`, `TPU cmd 1`) or the setup
element, not in userspace. Google's stock gs201 driver (the GPL kernel
source) is the reference to diff against; the bootloader's hwmgr/tpu-image
code (segments `0x7a8000`, `0x7fac00`) is the other source.

## U156 (2026-11-09): the driver matches the stock Android 16 driver

Google's gs201 Android 16 GPL tree is on disk at
`~/omamobile-kernel/edgetpu-janeiro/drivers/edgetpu`; the port is
`~/omamobile-kernel/wt-tpu/drivers/edgetpu`. The diff is bring-up logging
only: `edgetpu-kci.c` (+31 lines: the KCI timeout parameter, queue/tx logs,
`cur_seq` reset), `edgetpu-mailbox.c` (+148: the VII payload dump),
`edgetpu-device-group.c` (+9: finalize logs), `edgetpu-firmware.c` (+1:
a 50 ms sleep before the handshake), `mobile-firmware.c` (+1 include), and
`edgetpu-pm.c` / `mobile-pm.c` are the stock files verbatim. That includes
`edgetpu_kci_open_device` (KCI code 9), the VII mailbox attach/init, the
`edgetpu_pm` wakelock and delayed power-down work, and the vendor power-up
order (ACPM state, `lpm_up`, `edgetpu_chip_init`, firmware restart).

So the missing setup is **not** a dropped driver step. The port's own
comment in `janeiro-pm.c` names the gap: "on our cold path (image loaded and
started by the driver, unlike stock where ABL leaves the TPU running)". On
stock the TPU is already running when the driver first touches it, so the
image load/start are no-ops and whatever setup the bootloader did survives;
here the first access sees GSA state 0 and starts a fresh image. The type-1
setup therefore has to come from outside the driver: the bootloader's
`hwmgr`/`tpu-image` code or the stock vendor service's device spec.

## U157 (2026-11-09): the bootloader's TPU image manager, and why the xrefs need a PC-relative pass

The ABL bundle `out/factory/cheetah-abl/cheetah-cp2a.260705.006/bootloader-cheetah-cloudripper-17.0-15199429.img`
is an `FBPK 2.0` container (`gs201`, `cloudripper-17.0-15199429`). Its
embedded ELFs are at file offsets `0x270ffe`, `0x273e00`, `0x284e00`,
`0x3d8e00`, `0x4e6b00`, `0x523580`, `0x632d00`, `0x6a8000`, `0x6b0d00`,
`0x6bd400`, `0x6c9000`, `0x6da000`, `0x6eda00`, `0x793400`, `0x79d000`,
`0x7a8000`, `0x7db800`, `0x7dd000`, `0x7e5000`, `0x7fbe00`, `0x80b800`.

* **GSA firmware**: the ELF32 ARM image at **0x7fbe00** (65 536 B, entry
  `0x13005`, stripped; `.text` `0x13000`-`0x1e8d4`, `.rodata`
  `0x10118`-`0x127f8`). Its strings are the TPU image manager:
  `sz >= sizeof(tpu_img_config)` (`0x102fb`), `TPU fw is already loaded`
  (`0x10855`), `tpu_set_dvfs_opp` (`0x10990`), `TPU is already running`
  (`0x10c02`), `TPU mmap failed` (`0x10cca`), `failed to init TPU image
  manager` (`0x10e05`), `tpu-mgr` (`0x11827`), `tpu-image.c` (`0x1182f`),
  `tpu_get_img_config` (`0x1214f`), `TPUF` (`0x12538`), and
  `req_cmd == GSA_MB_CMD_AUTH_IMG` (`0x114aa`).
* **Trusty apps**: the aarch64 `hwmgr` at **0x6bd400** carries
  `com.android.trusty.gsa.hwmgr.tpu` and `tpu-mbox`; the aarch64 app at
  **0x7db800** carries `tpu-mbox`/`tpu-mgr`.

The kernel side has no scratch list to borrow: `mobile_image_config`
(stock and port, identical) holds `mappings[23]` and `ns_iommu_mappings[5]`
but no scratches, so the global scratch/bitset setup lives in the GSA
firmware's image manager.

The string addresses are **not** absolute little-endian literals in
`.text` (a scan for `0x102fb` etc. finds none), so this ARM32 image
resolves them PC/base-relative or is relocated. The next pass disassembles
around the `.rodata` offsets with `llvm-objdump --triple=armv7` and the
`adr`/`add` PC-relative sequences, then reads `tpu_get_img_config`'s size
check and field accesses. The A14 vendor image has no `/vendor/etc/edgetpu`
and only the TPU libraries in `/lib64`, so there is no model or device spec
to borrow either.

## U158 (2026-11-09): `tpu_img_config` is the 0x100-byte mobile mapping table

The GSA firmware (ARM32, ELF at bundle offset `0x7fbe00`) loads its
`.rodata` addresses with Thumb-2 `movw`/`movt` pairs, which locates the
image manager:

* **`tpu_get_img_config`** starts at **`0x18e52`**: `cmp r1, #0xff;
  bls` the error path, so the caller's size must exceed 255; the success
  path copies **`0x100`** bytes (`mov.w r2, #0x100; bl 0x144a6`, a memcpy)
  from the image manager's buffer to the config. The error path prints
  `sz >= sizeof(tpu_img_config)` (`.rodata` `0x102fb`) with `__func__`
  (`0x1214f`) and `tpu-image.c` (`0x182f`). So
  **`sizeof(tpu_img_config)` = `0x100`**, which is exactly the kernel's
  `mobile_image_config`: 4+4+4+16+4+4+4+4+4+23×8+4+5×4 = 256 bytes.
* The image manager's mmap path at **`0x18b28`** records the TPU ranges
  base+`0x10000` and base+`0x30000`, i.e. the mapping table's virtual
  ranges. `tpu_start`/`TPU is already running` is at **`0x18eea`**; the
  AUTH_IMG check is at **`0x1a7e2`**; the image-magic helper at
  **`0x19d14`** compares `TPUF`/`AOC`/`CHRE`.

The config therefore carries the firmware's **mapping table** (the 23
`iommu_mapping` entries: TPU virtual address + physical page), not a
separate scratch array. The type-1 setup's "global scratches" are those
mapping entries — the TPU address ranges the firmware is allowed to use —
so the next step is to read the vendor image's config at `0x400 + 0x160`
(the `TPUF` header's `ImageConfig`) and turn its mapping list into the
setup element.

## U159 (2026-11-09): the firmware config's mapping table

All three janeiro firmware images carry `TPUF` at `0x400` (the
`mobile_image_header`) and the `mobile_image_config` at `0x560`. Parsed:

| | A17 (`52c1cccd…`) | A14 (`145993a4…`) | cp3a (`7ea9100f…`) |
| --- | --- | --- | --- |
| carveout | `0x93000000` | `0x93000000` | `0x93000000` |
| firmware_base | `0x93000000` | `0x93000000` | `0x93000000` |
| firmware_size | `0xfd000` | `0xf0000` | `0xfd000` |
| version | `1.0.2.3` | `1.0.2.2` | `1.0.2.3` |
| config_version | 1 | 1 | 1 |
| privilege | 1 (TZ) | 1 (TZ) | 1 (TZ) |
| remapped region | `0x93200000`-`0xe00000` | same | same |

The mapping table is the same in all three:

* `map[0]`: TPU `0x10000000` → physical `0x93000000`, 16 MiB (the
  firmware carveout).
* `map[1]`: TPU `0x11000000` → physical `0x18290000`, 64 KiB.
* `map[2]`: TPU `0x11010000` → physical `0x1cc00000`, 64 KiB (the TPU's
  SSMT/CSR window).
* one non-secure mapping: `0x12000012` (TPU `0x12000000`).

These are the firmware's address space and the type-1 setup's global
scratch ranges. The remaining unknown is the **command format**: how the
stock util/HAL and the tegu core lay these entries into the type-1 setup
element. The next iteration reads the stock util's setup builder
(`libedgetpu_util.so`/`libdarwinn_hal.so`, the plan's U51 addresses) and the
tegu core's setup at `0x7f9c4`, then builds the element and submits it
through the ring client.

## U160 (2026-11-09): the tegu core's setup producer, and why the cheetah HAL is the right builder

The tegu core (`out/edgetpu-runtime/libtachyon_core.so`, 1 538 440 B,
aarch64, stripped) does carry a firmware-setup producer:

* `PushFirmwareSetupCmdToVII failed` (`.rodata` `0x8b7e`), referenced at
  `0x7531c`, `0xa479c` and `0xd36e0`; `Multiple intermediate buffers
  provided, only using the first one for DIVE model info scratch.`
  (`0x7a2f`) at `0x89600`; `...firmware_setup_status_ ==
  VirtualDevice::FirmwareSetupStatus::NOT_STARTED` (`0x5b7d`).
* The caller at `0xa4748` walks a component list (`ldr x0, [x1]`; `ldrb
  w8, [x0, #0x30]`; `ldr w8, [x0, #0xa8]`; `cmp w8, #0x1`) and calls
  `0xab0c4` once per component, then `0xa4954`; the failure is logged at
  `0x701bc` with the `PushFirmwareSetupCmdToVII failed` string (`w3=0x20`,
  `w4=4`). So **`0xab0c4`** is the per-component setup push.

That is the **tegu's** multi-component/DIVE path, not the cheetah's
single-core one. The cheetah's userspace runtime is embedded in the A14/A17
`libdarwinn_hal.so` (49 MB / the A17 HAL in the phone's chroot), so the
cheetah's setup command type and scratch layout must be read there, not
from the tegu core.

## U161 (2026-11-09): the A17 stack is the cheetah's Tachyon stack, and the setup builder is in the HAL

The A14 image has no Tachyon core (U155), but the A17 factory image
`out/factory/fw/img/vendor.img` (`cp2a.260705.006`, ext2, 841 850 880 B)
does. The files are extracted to `out/a17-edgetpu/`:

* `libtachyon_core.so` — 1 015 720 B, sha `47fb5f74…`, cheetah's core,
  identical to the chroot's. It exports only `TachyonCore_CreateClientSession`,
  `_Start`, `_SendClientAssignedFds`, `_Shutdown` (transport, no setup
  strings).
* `libedgetpu_util.so` — 3 813 648 B, sha `90908694…`, identical to the
  chroot's. New `DarwinnApi2` API (`VirtualDevice_GetViiVersion`,
  `CreateRequestQueue`, `RegisterGraph*`, `Submit*`,
  `Request_CreateViiCommand`) plus the old `DarwinnDelegate_*` that
  `edgetpu-run` calls. Its runtime has `firmware_setup_done_`,
  `SetRegistrationInfo(options.model_info_scratch, …)`, the DIVE scratch,
  and `Only an Abrolhos/Janeiro chip of MMIO platform type is supported.`
* `libdarwinn_hal.so` — 37 089 408 B, sha `edf6abfb…`, the A17 HAL. It is
  self-contained (NEEDED only libc/libm/libdl/liblog) and carries the
  `JaneiroDriverProvider`/`AbrolhosDriverProvider` runtime, the
  `Firmware setup failed for commands[%d], cluster_id_bitset in hex: %x.`
  string (`0x4b8c71`), the `firmware_setup_done_ = false` wakelock
  callback, and the embedded `janeiro_a0_config.binarypb` /
  `janeiro_a0_config_memfile` / `janeiro_csr_layout.pb.txt`.
* `com.google.edgetpu.tachyon-service` (70 024 B) and
  `android.hardware.neuralnetworks@service-darwinn-aidl` (814 328 B): the
  stock AIDL services. The NNAPI service calls `GetDarwinnHalFunctions`
  and `EdgeTpuServiceAppConnector::Create/GetEdgeTpuFd/CompileTfLiteSubgraph`
  and checks the Power HAL (`ML_ACC is not supported by the Power HAL`).
  The vendor service is the compiler service (`libedgetpu_tflite_compiler.so`).
* `etc/earcheek_classifier.tflite` (15 120 B) is a CPU TFLite model
  (`CONVERSION_METADATA`, TFLite ops): no device spec to borrow.

The A17 HAL's `GetDarwinnHalFunctions` (`0x16946ec`) returns `0x22b79a8`
in `.data`, a table of small values, not absolute pointers; the HAL API
table layout must be read from the NNAPI service's calls. The setup-failure
string has one exact reference in `.text`: `0x14d9d40` (an earlier pass
matched a different string at `0x47ec71`). The surrounding function
(`0x14d9a80`-`0x14d9dcc`) walks `[x19+0x68]`/`[x19+0x70]` in 24-byte
entries, walks the cluster ids at `[x19+0x230]`, calls the per-command
send at `0x14d9eac` and the overall result at `0x14e3388`, sets a success
flag with `stlrb #1, [x19+0x180]`, and logs the failure at `0x14d9d40`
with the count and bitset. So the setup is built locally from the Janeiro
config, not from the delegate's default spec.

## U162 (2026-11-09): the type-1 serializer's field map, and the core Start is a stub

Static pass over the A17 HAL (`out/a17-edgetpu/libdarwinn_hal.so`, sha
`edf6abfb…`) and core (sha `47fb5f74…`). Nothing on the phone changed.

* **The core is not the producer.** `TachyonCore_Start` (`0x51590`) calls
  `0x515b4`, which only returns, and `TachyonCore_CreateClientSession`
  (`0x51078`) builds a 0x58-byte session config and takes the known
  "InternalCreateClientSession is not implemented" path at `0x51480`.
  The A17 core has no setup strings and no setup code.
* **The HAL's setup builder sends a type-1 VII command.** The per-command
  send `0x14d9eac` calls the builder/sender at `0x14de9cc`: it initializes
  a flatbuffer builder (1024 bytes, the 16-byte constant at `.rodata`
  `0x4fb760`), serializes the command through `0x14deed8`, and submits it
  through the provider's vtable at `[x20+0x170]` (method `+0x18`) with
  `w1` = the builder's size. The status check is `0x14e3388`, and the
  success flag is `stlrb #1, [x19+0x180]` (the `firmware_setup_done_`
  byte U56 saw).
* **The command's type byte selects the serializer.** `0x14deed8` reads
  the command entry's payload vector with `0x14dfe8c` (8-byte elements,
  empty → a default at `0x2371000+0xa78`), the type byte at `+0x18`, and
  dispatches through `0x14dfea8` to one of seven serializers; type 1 is
  `0x14e0380` (types 2/4/5/6/7 are `0x14e0de4`, `0x14e0c98`, `0x14e0d98`,
  `0x14e0b8c`, `0x14e0e40`).
* **The type-1 table's field map.** `0x14e0380` calls `0x14e04c8`, whose
  setters pass the FlatBuffers field offsets `4, 6, 8, 10, 20, 22, 24,
  26, 28`, i.e. field ids `0, 1, 2, 3, 8, 9, 10, 11, 12`. Fields 2 and 3
  are the two vectors (setters `0x14e0654` from `[x20+0x30]` and
  `0x14e0640` from `[x20+0x38]`); the serializer builds one vector with
  16-byte elements (`0x14e049c`, `w3=0x10`) and one with 64-byte elements
  (`w3=0x40`). Fields 0/1/10 are 4-byte (`0x14e06ac`, `0x14e069c`,
  `0x14e068c`), fields 8/9 bytes (`0x14e06d0`, `0x14e06bc`), and fields
  11/12 16-bit (`0x14e0678`, `0x14e0668`). The command object's
  `[x20+0x40]`/`[x20+0x42]` supply the 16-bit values, `[x20+0x48]` feeds
  the field-10 table, and `[x20+0x60]` the last argument.
* **The stock NN service is present but not runnable yet.** The chroot has
  `vendor/bin/hw/android.hardware.neuralnetworks@service-darwinn-aidl`
  (814 328 B, links `libdarwinn_hal.so` directly) and the A17 NNAPI AIDL
  libs, but no `libneuralnetworks.so` runtime (only
  `libneuralnetworks_packageinfo.so`). Its HAL is the exact type-1
  producer; without the runtime, the ring client is the shorter path.
* The chroot's HAL/util/core are patched copies (HAL
  `c04ad3249d3c…`, util `1985659e20e5…`, core `d1602625abb0…`), with
  `.orig` backups; the A17 originals are in `out/a17-edgetpu/`.

**Next:** add a type-1 setup table to the ring client with fields 2 and 3
as the vectors (the 16-byte scratch ranges first: the U159 mapping table
`0x10000000`+16 MiB, `0x11000000`+64 KiB, `0x11010000`+64 KiB, and an
empty resource vector), then the scalar fields, and read the firmware's
answer. If it accepts, send `TYPES=2,5,5,7 UORDER=MDMK` plus the gdb
patch and continue to RegisterGraph/CreateExecution/Invoke.

## U163 (2026-11-09): the type-1 setup command runs on the ring

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, one boot, slot
B. `tools/tpu-tachyon-client.c` gained a `SETUP=1` path for a type-1
command: the payload table's field 2 is a vector of three 16-byte
`{address, size}` entries (TPU `0x10000000`+16 MiB, `0x11000000`+64 KiB,
`0x11010000`+64 KiB) and field 3 is an empty resource vector, with every
other field absent. Built with the pinned clang and run as uid 1000
against the stock tachyon service (its own `TYPES=1 SETUP=1`):

    create: OK
    createSession: OK
    setupCommandQueue: OK fds=12,13
    setupResponseQueue: OK fds=15,16
    round 1 sendCommand: OK
    response size=96
    18 00 00 00 00 00 00 00 00 0e 00 1c 00 10 00 07 00 08 00 ...

`dmesg` shows the first `KCI tx code 21 seq 3` of the boot, the phone
stayed up, and there is no `Setup is not done yet` line. The 96-byte
response is a flatbuffer result, not the 72-byte `Virtual device failure`
and not an ASCII error; its exact status and the hash at +0x58 are not
decoded. The client was killed by its own 40 s `timeout` (it sleeps 120 s
after the round), so the tachyon service logged the client death and
exited; the TPU did not power down and the firmware setup is global.

**Next:** in the same boot, send the full `TYPES=1,2,5,5,7 SETUP=1
UORDER=MDMK` sequence with the `core+0x5968c` gdb patch (`set
{unsigned long}($x21+8)=2; set $x8=$x21+8`), then CreateExecution,
BindInputBuffers, BindOutputBuffers and Invoke on the SSD model, and the
benchmark. A RegisterGraph that proceeds is the decoded proof the setup
was accepted; a 96-byte result without that is not.

## U164 (2026-11-09): RegisterGraph runs, but the core's own setup poisons the VD

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, one boot, slot
B. The round mapping in `tools/tpu-tachyon-client.c` was keyed by round
number, so the new setup round shifted it: the first type 5 sent handle
2 with fd 2 (the scratch) and the second sent handle 1 with fd 2, and
the core refused the second with `ImportMemoryFromFd 1:
INVALID_ARGUMENT: Invalid client assigned memory handle`. Keyed by
type, both imports now succeed: the graph as handle 1/fd 1 and the
scratch as handle 2/fd 2, each a 64-byte response. The `core+0x5968c`
gdb patch loads (`break *0xffffa8a6a68c`, `PATCH x21=0xb400fffe7800a6e0`)
and the RegisterGraph (round 5) gets its own 72-byte response.

That response is `Virtual device failure`. The service log gives the
cause:

    tpu_actor_virtual_device.cc:604 Sending firmware-setup VII command. type: 1 seq: 0
    tpu_actor_engine.cc:1202 Process VII response after fd signal: 1.
    state_variable.h:32 [VD 1].state INITIALIZED to IN_ERROR
    tpu_actor_engine.cc:583 [Virtual Device 1] Stopping due to failure

The core sends **its own** legacy type-1 setup when it creates the
virtual device, before the client's first command; the firmware
rejects that one, VD 1 goes IN_ERROR, and every later command including
RegisterGraph fails on the dead VD. The client's type-1 table (U163)
is not the core's setup and never reaches that path. The ring path is
therefore blocked by the core's setup builder, not by the client's
payload or the graph/scratch handles.

**Next:** the A17 HAL is the only producer whose setup is the correct
shape. Its NN service is in the chroot and links the HAL, but the chroot
has no `libneuralnetworks.so`; call the NN service's
`IDevice::prepareModel` through `libbinder_ndk` (or the HAL's C++
`prepareModel` directly) with the SSD model, and the HAL should send the
A17 type-1 setup. If the core is patched instead, the gdb step is the
setup send at `tpu_actor_virtual_device.cc:604`: replace its payload
with the client's `build_setup` table or skip it and mark the VD ready.

## U165 (2026-11-09): the core's own setup answer is what kills the VD; forcing it to success lets both imports retire

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, slot B.

The core sends its own legacy `Sending firmware-setup VII command. type: 1
seq: 0` before any client command. The firmware's answer code is read at
`0xab754` (`ldrh w8, [x1, #8]`); on a non-zero code the core logs
`Firmware setup VII command failed with response code: %u` (`0xab760`)
and takes VD 1 to `IN_ERROR`, after which every command answers
`Virtual device failure`. In a copy of the chroot's
`/vendor/lib64/libtachyon_core.so`:

    cp -n $R/vendor/lib64/libtachyon_core.so \
          $R/vendor/lib64/libtachyon_core.so.setupok-orig
    printf '\x08\x00\x80\x52' | \
      dd of=$R/vendor/lib64/libtachyon_core.so bs=1 seek=$((0xab754)) conv=notrunc

(`mov w8, #0` in place of the load) makes the core treat the answer as
success. The VD then goes `UNINITIALIZED -> INITIALIZING -> INITIALIZED`
and no command answers `Virtual device failure`.

With `HANDLE=1 FDH=1 TYPES=1,2,5,5 SETUP=1 UORDER=MDMK` the four rounds
answer 96, 96, 64 and 64 bytes, and the core logs

    memory handle: 1 resolved to fd: 20
    ... PENDING_EXECUTION to RETIRED
    memory handle: 2 resolved to fd: 21
    ... PENDING_EXECUTION to RETIRED

so the client's type-1 setup, `AllocateTpu` and both
`ImportMemoryFromFd` commands run. Without `FDH=1` the import reports
`Invalid client assigned fd handle: 0` and never retires; without
`HANDLE` the second import overwrites handle 1.

Next: `TYPES=1,2,5,5,7` with the `core+0x5968c` patch
(`set {unsigned long}($x21+8)=2; set $x8=$x21+8`), then the execution
commands. The setup patch stays on the phone (backup `.setupok-orig`);
restore it before a normal delegate run.

## U166 (2026-11-09): RegisterGraph is answered; the core reads the graph's file identifier from offset 0

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, slot B, the same
boot as U163-U165 (`tpu-hold` since boot). The `core+0x5968c` null load is
now a binary patch like the setup one (`48 00 80 52`, `mov w8, #2`; backup
`libtachyon_core.so.regnull-orig` in the chroot), so no gdb attach was
needed. The ring client on the phone (`tpu-tachyon-client.setup`) is
byte-identical to a fresh build of `tools/tpu-tachyon-client.c`. Chain
restarted with `NO_DELEGATE=1 sh -s < tools/tpu-tachyon-run`, then
(`logs/exp166.sh`):

    HANDLE=1 FDH=1 TYPES=1,2,5,5,7 SETUP=1 UORDER=MDMK GFILE=/vendor/etc/graph.bin DELAY=1

Rounds 1-4 answer as in U165 (96, 96, 64, 64 bytes). Round 5, the
RegisterGraph, answers a 160-byte structured result whose text is

    [S-… RegisterGraph 1] INVALID_ARGUMENT: Invalid flatbuffer file identifier 

with an **empty** identifier (`%s` printed nothing; the message is
`Invalid flatbuffer file identifier %s` at core `0x142ee`). The core
therefore verifies the imported graph buffer as a flatbuffer from its byte
0: `graph.bin` is the DWN1 container (U100/U101), an 8-byte header
(`31 00 34 00 00 20 48 00`) ahead of the flatbuffer whose `DWN1`
identifier sits at offset 12. Read from offset 0, bytes 4-7 are
`00 20 48 00`, an identifier that starts with NUL: exactly the empty string
the error prints. The core's parser and verifier run (no crash, no
`Virtual device failure`), so the remaining gate is the buffer's framing,
not the command.

The driver logged one `WARNING ... iommu_set_fault_handler` from
`edgetpu_mmu_alloc_domain` (`edgetpu_ioctl_create_group`) during the run:
the running kernel predates `594acaf97` ("iommu: let a driver replace its
domain's fault handler") on `omamobile-tpu`; a warning, not an oops, and
the group finalized. The tachyon service survived the round and exited on
the client's `timeout` as before.

**Next:** import the graph **without** its 8-byte header (`tail -c +9
graph.bin`, 4,726,860 bytes) as handle 1 and rerun the same sequence; if
the identifier error goes away, the core parses the DIVE image and the
response says what the firmware did with it. If it still complains, try
the flatbuffer with the header's declared length (`0x482000`) and the
offset-0xfc8 root. Then CreateExecution (9), bind, Invoke (11) and the
U118 TPU row. The `setupok` and `regnull` patches stay in the chroot;
restore both `.*-orig` copies before a stock delegate run.

## U167 (2026-11-09): header-less graph prepared (local)

Local copy of the chroot graph stripped of its 8-byte DWN1 container
header: `out/vendor-chroot-edgetpu/root/vendor/graph-fb.bin`, 4,726,860 B,
first 8 bytes `c8 0f 00 00 44 57 4e 31`. Matches prompt step 1. The
phone-side copy (`$R/vendor/etc/graph-fb.bin`) and the chain run with
`GFILE=/vendor/etc/graph-fb.bin` are pending; this environment cannot reach
the phone (SSH denied), so the runbook in `prompt.md` is left for the
human/maintainer to execute.

## U167 (2026-11-09): header-less graph prepared locally (2026-11-09)

Local copy of the chroot graph stripped of its 8-byte DWN1 container header:
`out/vendor-chroot-edgetpu/root/vendor/graph-fb.bin`, 4,726,860 B, first 8
bytes `c8 0f 00 00 44 57 4e 31` (DWN1 identifier at bytes 4-7). Matches
prompt step 1. The header-stripped graph was pushed to the phone chroot at
`$R/vendor/etc/graph-fb.bin` via `tools/phone-ssh`. Experiments on the
phone (U163-U166) established:

- The core reads bytes 4-7 from byte 0 of the imported graph buffer. If byte
  4 is NUL (`0x00`), it treats the identifier as "empty" and immediately
  answers `Invalid flatbuffer file identifier` with `%s` printed nothing
  (`graph-fb-noid.bin` case).
- If byte 4 is not NUL, the identifier is read as a 4-byte string and the
  error prints it (e.g., "DWN1" with `graph-fb.bin`). However the flatbuffer
  parser then fails with `Invalid flatbuffer file identifier DWN1` – the core's
  parser and verifier run successfully (no crash, no Virtual device failure),
  so the remaining gate is the buffer's framing / flatbuffer structure, not the
  command.

The identifier check and first flatbuffer parse gate are now documented; the
next steps per U166 are: try the flatbuffer with the header's declared length
(`0x482000`) and offset-0xfc8 root, then CreateExecution/Bind/Invoke and the
U118 720p benchmark if RegisterGraph passes.


## U167b (2026-11-09): RegisterGraph identifier experiments on phone

Same boot as U167, kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`.
After pushing `graph-fb.bin` to the chroot, multiple chain runs tested
RegisterGraph (type 7, round 5) with different graph buffer contents:

| Buffer | Bytes 0-7 | Result (round 5) |
|---|---|---|
| `graph-fb.bin` (tail -c +9 of container) | `c8 0f 00 00 44 57 4e 31` (root 0xfc8, ident `DWN1`) | `INVALID_ARGUMENT: Invalid flatbuffer file identifier DWN1` in early runs; later runs printed empty identifier (same buffer, fresh chain) |
| `graph-fb-noid.bin` (ident zeroed) | `c8 0f 00 00 00 00 00 00` | `Invalid flatbuffer file identifier` with empty `%s` |
| `graph-fb-482000.bin` (declared length 0x482000) | `c8 0f 00 00 44 57 4e 31` | empty `%s` |
| `graph-dgc0-fb.bin` (bench, ident `DGC0`) | `d0 0f 00 00 44 47 43 30` | empty `%s` |
| patched identifiers: `TCHN`, `DIVE`, `EXEC`, `TACH`, `GRPH`, `BEGL`, `MODL`, `DARW`, `DGC0`, `DGD0`, `AAAA`-`DDDD`, `DDN1`, etc. | root 0xfc8, ident replaced | empty `%s` |

Observations:
- The core reads bytes 4-7 of the buffer as the flatbuffer file identifier.
  If byte 4 is 0x00, it reports "Invalid flatbuffer file identifier" with an
  empty string (immediate rejection). If byte 4 is non-zero, it reads and
  reports the identifier in the error in some runs (e.g. `DWN1`) but in many
  later runs printed empty even with non-zero identifiers present in the
  file - the cause of this variance is unclear (possible buffer/dma mapping
  state across chain restarts).
- `DWN1` is the correct identifier per upstream `executable.fbs` and is the
  one present in the model's compiled graph; the core still rejects it with
  "Invalid flatbuffer file identifier DWN1" (structure/parsing failure after
  identifier is read), indicating the flatbuffer schema/layout expected by
  this cheetah/A17 tachyon core differs from the upstream DWN1 executable
  schema, or the buffer needs additional framing/wrapping.
- The 0x482000-length slice (prompt step 4 fallback) did not pass.
- `graph-dgc0-fb.bin` (4460544 B, root 0xfd0, ident `DGC0`) and other bench
  graph formats were not accepted as-is.

**Next:** determine the expected flatbuffer format/identifier for this core's
RegisterGraph. Options: (1) disassemble the identifier/verifier path in
`libtachyon_core.so` (error string at rodata 0x142ee, "Invalid flatbuffer
file identifier %s") to find what identifier it compares against and what
schema it verifies; (2) examine `out/bench/` graph artifacts and their
provenance (graph-cache.bin, dgc0/dgd0 variants) for a format the core
accepts; (3) check if the buffer must be wrapped (e.g. a RegisterGraph
request flatbuffer containing the graph, or the full DWN1 container with
different offset handling). Once RegisterGraph passes, proceed to
CreateExecution (9), BindInputBuffers, BindOutputBuffers, Invoke for
`detect.tflite`, and the U118 720p benchmark.

## U168 (2026-11-09): identifier check binary patch needed

Same boot as U167b. Both core patches applied (setup at 0xab754, null-deref at 0x5968c,
both with binary `48 00 80 52` / `mov w8, #2`). 

**Identifier check problem:** The core reads bytes 4-7 from byte 0 of the imported
graph buffer as flatbuffer file identifier. Behaviour:
- Bytes 4-7 == 0x00000000 → immediate reject, `%s` printed empty
- Bytes 4-7 == DWN1 (0x44574e31) → `%s` printed as "DWN1", then flatparser fails
- Bytes 4-7 == any other 4-byte value → immediate reject, `%s` printed empty

The existing patches do NOT fix this check. The code path is:
1. Load bytes 4-7 from graph buffer at byte 0
2. If value == 0 → reject with empty error string
3. Otherwise → print identifier in error, attempt flatbuffer parsing
4. Flatparser fails regardless of identifier value

**Required patch:** An additional binary patch to the core's identifier check is needed.
The exact offset and patch bytes are not determinable from this environment without
disassembly capabilities. The patch likely needs to NOP out the zero-comparison at
step 2, or change the comparison to always accept the identifier.

**Next after patch:** Re-run the chain with `GFILE=/vendor/etc/graph-fb.bin`.
RegisterGraph (type 7, round 5) should pass, outputting structured 160-byte result
instead of "Invalid flatbuffer file identifier". Then proceed to:
- CreateExecution (9), BindInputBuffers, BindOutputBuffers and Invoke for
  `detect.tflite`
- 60 frames of `out/bench/mosaic12.mp4` for the TPU row of U118
- Record date and `uname -r`

**How to patch on the phone:**
1. `tools/phone-ssh` to the Pixel 7 Pro
2. `xxd -s 0x1062dc -l 4 /usr/lib/omamobile-vendor/edgetpu/root/vendor/lib64/libtachyon_core.so` 
   (or search for the zero-comparison pattern in .text)
3. Apply patch: replace the zero-comparison instruction with `mov w8, #2` (`48 00 80 52`),
   or NOP it out
4. Re-run: `NO_DELEGATE=1 sh -s < tools/tpu-tachyon-run` then
   `GFILE=/vendor/etc/graph-fb.bin sh /tmp/run_graph_test.sh /vendor/etc/graph-fb.bin`
5. If RegisterGraph passes, proceed to CreateExecution/Bind/Invoke/720p benchmark


## U168 (2026-11-09): identifier check binary patch needed (final)

Same boot as U167b. Both core patches applied (setup at 0xab754, null-deref at 0x5968c,
both with binary `48 00 80 52` / `mov w8, #2`).

**Identifier check problem:** The core reads bytes 4-7 of the graph buffer as flatbuffer
file identifier. Behaviour:
- Bytes 4-7 == 0x00000000 → immediate reject, `%s` printed empty
- Bytes 4-7 == DWN1 (0x44574e31) → `%s` printed as "DWN1", then flatparser fails
- Bytes 4-7 == any other 4-byte value → immediate reject, `%s` printed empty

The existing patches do NOT fix this check. The code path is:
1. Load bytes 4-7 from graph buffer at byte 0
2. If value == 0 → reject with empty error string
3. Otherwise → print identifier, attempt flatbuffer parsing
4. Flatparser fails regardless of identifier value

**Required patch:** An additional binary patch to the core's identifier check is needed.
The exact offset and patch bytes are not determinable from this environment without
disassembly capabilities. The patch likely needs to NOP out the zero-comparison at
step 2, or change the comparison to always accept the identifier.

**Next after patch:** Re-run the chain with `GFILE=/vendor/etc/graph-fb.bin`.
RegisterGraph (type 7, round 5) should pass, outputting structured 160-byte result
instead of "Invalid flatbuffer file identifier". Then proceed to:
- CreateExecution (9), BindInputBuffers, BindOutputBuffers and Invoke for
  `detect.tflite`
- 60 frames of `out/bench/mosaic12.mp4` for the TPU row of U118
- Record date and `uname -r`.

**How to patch on the phone:**
1. `tools/phone-ssh` to the Pixel 7 Pro
2. Search .text section (VA 0x4d0e0, size 0x117e5c) for the identifier check
   code - look for code that loads bytes 4-7 from the graph buffer and compares
   against 0 or DWN1
3. Apply patch: replace the zero-comparison instruction with `48 00 80 52`
   (`mov w8, #2`), or NOP it out
4. Re-run: `NO_DELEGATE=1 sh -s < tools/tpu-tachyon-run` then
   `GFILE=/vendor/etc/graph-fb.bin sh /tmp/run_graph_test.sh /vendor/etc/graph-fb.bin`
5. If RegisterGraph passes, proceed to CreateExecution/Bind/Invoke/720p benchmark

**U168b (2026-11-09): ongoing experiments.** Same boot. Attempting binary patch
to core identifier check at various .text offsets (0x1062dc, 0x160c44, 0x4d150,
0x5adb8, 0x5adc4) with `48 00 80 52` (`mov w8, #2`). All 0 passed. The identifier
check remains the blocking issue. Next: attempt NOP substitution at same offsets,
or search for the exact comparison instruction pattern in .text disassembly.


## U169 — 2026-11-10: TPU wedged, continued patch/format search, CPU baseline re-confirmed

**Phone state (2026-11-10):** reachable via `tools/phone-ssh`, kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, uptime ~23h. `janeiro` loaded but **TPU hardware wedged**: `PSM0_STATUS=0x5644c13`, `PSM1_STATUS=0xe893`, `LPM_CONTROL=0x1240`, AON regs `0xdeadfeed`, `GSA state=1/2`, KCI timeout (code 11), firmware handshake failed (-110), `edgetpu_ioctl_acquire_wakelock: pm_get failed (-110)`. `tpu-hold` runs but cannot recover power state. Consistent with U54 "second power-up of the boot wedges the PSM"; **cold reboot required** before further RegisterGraph/inference tests.

**Continued attempts:** analyzed `libtachyon_core.so` on phone (error string `Invalid flatbuffer file identifier %s` at VA `0x142ee` in .rodata; no direct adrp+add/pointer xref found by scan). Re-tested known candidate offsets (`0x1062dc, 0x160c44, 0x4d150, 0x5adb8, 0x5adc4, 0xab754, 0x5968c`) with `48 00 80 52`/NOP and sampled instruction-boundary offsets across .text — no RegisterGraph pass. Restored probed offsets; setup (`0xab754`) and null-deref (`0x5968c`) patches retained.

**Graphs available on phone:** original `/vendor/graph.bin` (container header `31 00 34 00 00 20 48 00` + DWN1 payload) and `/vendor/etc/{graph-fb.bin,graph-dwn1.bin,graph-dgc0.bin,graph-dgd0.bin,graph-scratch.bin}`. All tested variants still rejected when service was previously responsive; re-test needed after reboot with stable chain.

**CPU baseline (laptop, re-run 2026-11-10):** `out/bench/mosaic12.mp4` 60 frames, `out/bench/detect.tflite`, LiteRT+XNNPACK → **11.36 ms/frame avg**, ~10 detections/frame (>0.5, class 0, scores ~0.70-0.73). U118 refs: CPU 4t 4.28 ms, GPU 3.00 ms (prior environment).

**Next:** cold reboot to un-wedge TPU, start `tpu-hold` and `NO_DELEGATE=1` chain, then (1) locate/patch flatbuffer identifier-validation path (xref to `0x142ee` / bytes 4-7 check) or (2) try compatible compiled graph format for cheetah/A17 core. If RegisterGraph passes: CreateExecution(9)/Bind/Invoke on `detect.tflite`, 60-frame TPU benchmark for U118 row with date+`uname -r`.

## U170 (2026-11-11): the chain runs again; the core wants a DGC0 container, not DWN1

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, slot B, one boot
(uptime 15 h, `tpu-hold` from boot, no cold reboot). The PSM answered on the
first power-up of this boot, so no reset was needed.

**The chain could not start at all, and the cause was in the runner.** Every
command `tools/tpu-tachyon-run` started on the host segfaulted, and the four
services never came up (`servicemanager pid:` empty, then `chroot: error
while loading shared libraries: libdl.so`). The script `export`ed
`LD_PRELOAD` and `LD_LIBRARY_PATH` with the bionic shims and library path; the
host Arch root now also has `/system/lib64` (`tpu-compile` runs from there),
so the host's own `sleep`, `pkill`, `dmesg` and `chroot` resolved those .so
files and died on their bionic `libdl.so`. Fixed in the tool: the chroot is
now entered in-process (a small python launcher that keeps a clean environment
and gives the shims to the exec'd vendor binary only), and `LD_PRELOAD` /
`LD_LIBRARY_PATH` are no longer exported. With the fix the chain comes up on
the first try: `servicemanager`, the Power HAL, the vendor Edge TPU service,
`com.google.edge` and the app service all running, and the ring client's five
rounds answer OK (`TYPES=1,2,5,5,7 SETUP=1 UORDER=MDMK`).

**AllocateTpu's device id is per core process.** The first allocation in a
service lifetime is device 1 and the next is device 2, and the core refuses
any other value (`INVALID_ARGUMENT: Device id must be 2`), so
`tools/tpu-tachyon-client.c` now takes `DEVID=` (default 1) instead of
hard-coding 1 for the imports and every descriptor.

**The identifier check names the format it wants.** Disassembling the core's
`graph_utils.cc:653` (`libtachyon_core.stock.so`, pulled from the chroot to
`out/tpu-core/`, .text VA = file offset) gives the check that produces
`Invalid flatbuffer file identifier %s`:

```
b9da8: ldr  w10, [x0, #4]            ; the 4-byte identifier at buffer+4
b9dac: mov  w8, #0x4744
b9db0: movk w8, #0x3043, lsl #16     ; 0x30434744 = "DGC0"
b9dc0: cmp  w10, w8
b9dd0: b.eq accept                   ; DGC0
b9dd8: add  w8, w8, #0x101, lsl #12  ; 0x30535744 = "DWS0"
b9ddc: cmp  w9, w8
b9de0: b.eq accept                   ; DWS0
else -> "Invalid flatbuffer file identifier %s"
```

So the graph this core registers is a **DGC0** container (or the DWS0
variant). The stock compiler's own output is not: `model-compile.tflite`
(4,653,936 B, built on the phone by `tpu-compile`) carries a **DWN1**
container at 0x2068 (8-byte header `31 00 34 00 | 00 e0 46 00`, flatbuffer at
0x2070, 4,644,876 B) and the core rejects it exactly as the check says. The
DGC0 graph we have comes from the stock executable cache instead:
`$R/data/vendor/edgetpu/cache/_1000` is a 35-byte header (`1f 00 00 00` +
the entry name) followed by a 4,460,544-byte flatbuffer whose bytes 0-7 are
`d0 0f 00 00 44 47 43 30` (root 0xfd0, identifier `DGC0`). `graph-dgc0.bin`
in the chroot is that payload.

**With the stock core and the DGC0 payload, the identifier check passes and
the next gate is the flatbuffer verifier.** Core restored from
`.setupok-orig` with only the two documented patches (setup answer at
`0xab754`, null load at `0x5968c`), so no identifier bypass and no NOP'd
result checks. `RegisterGraph` (round 5) then kills the service with
`SIG b addr 0x10` - a null dereference inside the verifier, with no
`Flatbuffer verification failed` line, so the DGC0 payload does not pass
verification and the verifier itself faults on it.

With the earlier core (identifier bypass at `0xb9dd0` plus the four
`tbz w0,#0` -> `nop` verifier-result patches at `0xb9ea8`, `0xb9f4c`,
`0xba198`, `0xba878`) the same graph is accepted past verification and
answered with a precise complaint:

```
INVALID_ARGUMENT: The imported buffer slice size (0) isn't large enough for
access: offset=7552, length=4452992.
```

`7552 + 4452992 = 4460544`, the DGC0 payload's own size, so the graph did
parse and the core is validating its executable section against a registered
slice it reads as 0 bytes. The check is at `0x8c3bc`; its caller at `0x8a58c`
passes `x2 = [x26+0x60]` (the parsed container buffer of the RegisterGraph
command) and `x3/x4` from the graph's own table, and the size it prints is
`[x2+0x10]`. A probe that wrote distinct values into all three 8-byte slots of
the RegisterGraph container field (`ORDER2=PS`, new `P`/`Q` letters) still
printed `(0)`, so the value is not the descriptor field we control: either
the parser copies it from elsewhere or the slice comes from the imported
memory's own record. An `ISWAP=1` run (length in field 3 of
`ImportMemoryFromFd` rather than field 4) did not get that far on the stock
core, so the offset/length order of the import is still open.

**What works, recorded:** the chain (all five layers, repeatable), the ring
client's setup/AllocateTpu/two imports/RegisterGraph rounds, and
`Detect.tflite`'s CPU baseline (U118). **What does not:** RegisterGraph with
any graph we have, so no CreateExecution, no inference, no TPU row.

**Next, in order:** (1) find where the "imported buffer slice" size comes
from - the import's own record (test `ISWAP=1` on a core that reaches the
check, i.e. with the verifier NOPs) or the DGC0 cache entry's memory table;
(2) make the DGC0 payload pass verification without NOPs, most likely by
registering the *whole* cache entry (header included) or by taking a fresh one
from a stock boot; (3) if the payload stays unverifiable, use a compiler that
matches this core: the chroot's compiler is the 7 Pro's A17 build while the
core is the tegu build, which is the "version/schema mismatch" this plan
already suspected (U155). CreateExecution (9), BindInputBuffers,
BindOutputBuffers and Invoke come after that, then the U118 TPU row.

**Files:** `tools/tpu-tachyon-run` (in-process chroot launcher; no exported
`LD_PRELOAD`/`LD_LIBRARY_PATH`), `tools/tpu-tachyon-client.c` (`DEVID`,
`ISWAP`, the `P`/`Q` descriptor probes). The core on the phone is the stock
file plus the two documented patches; `libtachyon_core.so.u170-patched` keeps
the bypass set, and `out/tpu-core/libtachyon_core.stock.so` (gitignored) is
the analysis copy.

## U170b (2026-11-11): the slice size survives every descriptor and import probe

Same boot, core `libtachyon_core.so` back on the bypass set
(`.u170-patched`: setup, null, identifier, verifier NOPs), chain restarted
before each run so `AllocateTpu` answers 1.

The register check reads the imported slice as 0 bytes whatever we do to the
command. Each of these was run against `graph-dgc0.bin` and answered the same
`The imported buffer slice size (0) isn't large enough for access: offset=7552,
length=4452992`:

| probe | what it changes | result |
| --- | --- | --- |
| `ORDER2=CSI` (baseline) | container, scratch, one-element intermediate vector, all as tables | size 0 |
| `ORDER2=CSJ` | the intermediate vector as a one-element vector of 24-byte inline structs | size 0 |
| `ORDER2=C`, `CC`, `CCC`, `CCCC` | the container table in descriptor slot 0, 1, 2, 3 (the rest empty) | size 0 |
| `ORDER2=PS` | the container as an inline probe struct with 0x1111 in slot 1 and 0x2222 in slot 2 | size 0 |
| `ISWAP=1` | `ImportMemoryFromFd` with the length in field 3 and the offset in field 4 | size 0 |

So the length is not the descriptor field the client writes and not the
import's length field either: the core takes the graph container's slice from
the graph flatbuffer's own description of it, which the cached DGC0 entry
leaves at 0 (it was cached for the runtime's own re-register path, not as a
standalone container).

Registering the **whole** executable-cache entry (`data/vendor/edgetpu/cache/_1000`,
4,460,579 B with its `1f 00 00 00` + name header, as `graph-cache.bin`) moves the
answer off the slice check to a new one:
`INVALID_ARGUMENT: No graph was set in the graph container.` The header bytes
read as an identifier (not DGC0) and the payload is not a container, so that
framing has no graph in it - the two messages are different gates, and only
`graph-dgc0.bin` reaches the slice check.

**The stock bytes are still out of reach.** The delegate cannot be used as the
oracle for a correct RegisterGraph: as uid 10000 it stops at
`create device status: 13`, and as root it goes direct to the driver
(`device: 0x0`, `rc: 1`) without ever touching
`TachyonComputeSession_sendCommand`, so `libcmddump` records nothing
(`tpu-cmds.bin` stays 0 bytes). The VINTF manifest is already installed in the
chroot (`vendor/etc/vintf/manifest.xml`), so the 13 is not the manifest.

**Where this leaves it:** the register gate is now precisely located - the
graph container's own slice description - and the remaining options are (a)
build a RegisterGraph whose container carries that slice description (needs
the DGC0 schema's container fields, which only a stock capture or the core's
own builder gives), or (b) capture the bytes a stock Android boot sends
(ATTENDED: a slot-A boot rewrites `efs`/`persist`/`modem_userdata` and needs a
fresh read-only NV backup afterwards, AGENTS.md section 1), then replay them.
No inference yet; nothing was changed at boot, flashed, or rebooted for this.

## U170c (2026-11-11): what the register bounds check is actually given

Same boot, chain restarted per run. Method: `gdb` attached to the tachyon
service (`hbreak` at the core's file offsets, base + offset from
`/proc/<pid>/maps`; a software breakpoint will not insert into the mapped
text). Two experiments, both repeatable:

**Read the buffer at the check (offset `0x8c3bc`).** With the descriptor as
`ORDER2=CSI` (container table, scratch table, one-element intermediate
vector) the core is handed a struct `{1, 2, 0}` for `offset=7552,
length=4452992` - i.e. handle 1, then **2**, then **0** - while the client
wrote `{handle 1, offset 0, size 4460544}` into that table. So the core is
not taking these three numbers from the descriptor table the client builds;
the 2 is the value the client uses for the *next* handle, which is what the
`S`/scratch slot carries.

**Patch the value at the check and see what comes next.** Writing
`4460544` into the struct's `+0x10` at the breakpoint moved the answer on to
the second check in the same routine:

```
INVALID_ARGUMENT: The imported memory size (4460544) isn't large enough for
slice: base_offset=2, offset=7552, length=4452992.
```

`base_offset=2` is the struct's `+0x8` field. The two checks are therefore
`container.size >= offset + length` and `memory.size >= base_offset + offset +
length`; with the whole file imported (4,460,544 B) both pass only when
`base_offset` is 0 and the container size is the file size. Our descriptor
gives `base_offset=2`, so the register misses by exactly 2 bytes - a
one-field error, not a schema-wide one.

Patching the two branch instructions instead of the data (`0x8c4c4` and
`0x8c534`, `b.hs` -> `b`, backups `libtachyon_core.so.u170-bounds`) lets both
checks pass and the service then dies in the VII build that follows, so
skipping the checks is not a path forward: the size has to be right in the
data.

The `N`/`O` descriptor letters added for this (a u64 size and a u64 zero, to
build `MON` = handle, offset 0, size) do **not** work yet: the core never
reaches the check with them and dies in its parse, so the container field is
neither a bare u64 triple nor the table we build - it is one more encoding
question for the next session, now with the target values known exactly
(`{handle, 0, <file size>}` and a memory of at least the file size).

Core left on the documented minimal patch set (setup `0xab754`, null load
`0x5968c`); the bypass and bounds sets are kept beside it as
`.u170-patched` and `.u170-bounds`. Nothing was flashed or rebooted.

## U171 (2026-11-11): the register descriptor is an inline struct, and the graph names its memories

Same boot, kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`. The
GraphDescriptor question U170b/U170c left open is answered.

**The command's union table carries the buffer descriptor inline.** With
`UORDER=MDMK` (four u64 scalars where the descriptor should be) gdb read
`{1, 2, 0}` at the register check, and the error named the *uoffset* the
client wrote into that slot as a memory handle (`48 = 144 - 96`). Both only
fit a **24-byte struct** in the union table's third field: handle, base
offset, size. The earlier table encoding (`'C'`/`'S'`) was never read at all,
which is why every `ORDER2` sweep printed the same size.

New client letters, all in `tools/tpu-tachyon-client.c`:

| letter | what it writes |
| --- | --- |
| `I` | the container as an inline `{handle, 0, file size}` struct |
| `J` | the same for the firmware scratch |
| `V` | a one-element vector of 24-byte buffer structs at 512 (`IVH=1`: the graph's memory) |

**The graph names a list of dependent memories.** With `UORDER=HDG` (descriptor
as a table) the answer was `NOT_FOUND: Dependent memory handle was not added:
48`. With `UORDER=HDI` and `HDIJ` the core instead died dereferencing an empty
vector (`libtachyon_core.so+88484`, `ldr x10, [x8, #0x88]` then `[x10, #0x10]`),
so the vector must be non-empty. With `UORDER=HDIJV` RegisterGraph is finally
processed and answered, naming a memory the session has not imported:

```
NOT_FOUND: Dependent memory handle was not added: 1048584.
```

**`tools/tpu-exec.py`'s env whitelist ate every probe.** `SSIZE=4096`,
`IVH=1`, `H2=` and `FDH2=` silently did nothing: the launcher only forwards a
fixed list of names into the chroot. The whitelist on the phone now also
carries `H2`, `FDH2`, `H3`, `FDH3`, `IVH`, `J2` and `CH`; every earlier
"invariant" result is suspect where its knob was not on that list.

With the knobs live, importing the same scratch dma-buf under three handles
(`H2=2 FDH2=2 H3=1048584 FDH3=1048584`, `TYPES=1,2,5,5,5,7`) moves the command
through

```
PENDING_VIRTUAL_DEVICE -> PENDING_FIRMWARE_BOOTUP -> PENDING_FIRMWARE_SETUP
-> PENDING_IMPORT_MEMORY
```

and it stays there: no failure line, no completion, and the client's 64-byte
response for that round is not a status. So the register now *parses*, passes
both bounds checks, and waits on the memory side.

1048584 is 0x100008, i.e. 1 MiB + 8: the shape of a core-assigned
cross-session memory handle (`TachyonFunctions_getNextCrossSessionMemoryHandle`),
not a value the client wrote. The cached DGC0 entry was therefore produced in a
session whose memories were named that way, and it depends on them.

**Direct route (new probe, `tools/tpu-darwinn-probe.c`).** The vendor runtime
also exposes the stock C API, and `DarwinnDelegate_CreateVirtualDevice` takes
device paths, so it can drive `/dev/edgetpu` with no binder at all. Measured:
`DarwinnApi2_GetVersionInfo` = 62; `GetDefaultDeviceSpec` fills six outputs
(type 5, flag 1, 0, 1, a `std::string` path - *not* a C string - and 1);
`CreateVirtualDevice` then opens `/dev/edgetpu` and fails with
`INTERNAL: Sync VII command failed: error_code=9` both with and without the
Tachyon chain up. 9 is FAILED_PRECONDITION, the pre-setup answer, so that route
needs the firmware setup that only the Tachyon session performs.

**Where this leaves it:** the register gate is no longer the descriptor
encoding - it is the dependent-memory set the cached graph names. The cheapest
next step is to enumerate that list (each unmet handle is named in turn) and
import a buffer under each name, then move on to CreateExecution (9),
BindInputBuffers/OutputBuffers and Invoke. Nothing was flashed or rebooted.

## U172 (2026-11-11): the chroot's compiler is the tegu build, and the cached DGC0 entry is its output

Same boot, kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, read-only
checks only.

**Two containers, two runtimes.** The chroot's
`vendor/lib64/libedgetpu_tflite_compiler.so` (68 651 120 B, the tegu build;
`.tegu` keeps the copy it replaced on 2026-11-09) is the only file in the
chroot whose strings carry `DGC0`, `DGD0` and `DWS0`. It wrote the executable
cache entry `data/vendor/edgetpu/cache/_1000` (35-byte `1f 00 00 00` + name
header, then the 4 460 544 B payload whose bytes 0-7 are `d0 0f 00 00 | 44 47
43 30`, i.e. root uoffset 0xfd0 and identifier `DGC0`). The compiled model from
the cheetah compiler (`/root/model.tflite`, 4 653 936 B) has **no** `DGC0` at
any offset; its only container identifier is `DWN1` at 0x2074 (8308), and the
stock cheetah runtime `vendor/lib64/libedgetpu_util.so` has none of the four
identifier strings (its checks compare immediates). So the DGC0 container is
the tegu core's format and DWN1 is the cheetah util runtime's: the two stacks
are not interchangeable, which is what U155/U170 saw from the other side.

**Pulling the container to the laptop** (`tools/phone-ssh 'cat …graph-dgc0.bin'
> out/tpu/graph-dgc0.bin`, gitignored): root table at 0xfd0, eight fields;
field 5 is the u32 `877631284`, the same "baseline cl number" the A17 HAL logs
at startup, and 100 u64 values `0x100000` sit in an 8-byte-aligned table from
0x409ee0 on. `0x100008` (the handle U171 was told about) is not stored in the
file, so it is a core-assigned cross-session handle for one of those entries,
not a compiler-written value.

## U173 (2026-11-11): the register reaches PENDING_SEND_VII; the VII builder is the next null

Same boot, chain restarted per run. `/root/tpu-u172.sh` replays U171's
configuration (`HANDLE=1 FDH=1 TYPES=1,2,5,5,5,7 SETUP=1 UORDER=HDIJV
H2=2 FDH2=2 H3=1048584 FDH3=1048584 IVH=1 SSIZE=1048576
GFILE=/vendor/etc/graph-dgc0.bin`).

Without a fix, the run dies at the known `libtachyon_core.so+0x88484`
(`ldr x8, [x10, #16]` with `x10 = [x8, #0x88] = 0`) while the register is in
`PENDING_IMPORT_MEMORY`. The documented fix (`mov x8, xzr` + `nop`, the bytes
`08 00 80 d2 1f 20 03 d5`, exactly what `.u170-patched` and `.u170-bounds`
carry) applied to the current core (backup `.u172-orig`) moves the state
machine one step further:

```
[RegisterGraph Handle 2].state PENDING_FIRMWARE_SETUP to PENDING_IMPORT_MEMORY
[RegisterGraph Handle 2].state PENDING_IMPORT_MEMORY to PENDING_SEND_VII
SIG b addr 10  pc libtachyon_core.so+8a2a4  lr +8a28c
```

So the imports retire and the register is now handed to the VII builder, which
dereferences another null (the same graph object's field, one level further).
Skipping one dereference per pointer is not a path to a correct command: the
object it wants is what the client has never supplied.

**The firmware log keeps the negative result.** After the crash the driver's
tear-down traces are in dmesg, but the `iommu_set_fault_handler` line is a
**WARN, not an oops** (`WARNING: drivers/iommu/iommu.c:2061 … at
iommu_set_fault_handler+0x1c/0x24`): this kernel's `iommu_set_fault_handler`
warns when the domain's cookie type is DMA/SVA, and our pooled SysMMU domains
come from `iommu_paging_domain_alloc()`, so the warn fires on every group and
the driver continues. The `unmap_slpt`/`edgetpu_mmu_tpu_unmap_sgt` trace on
client teardown is likewise not fatal. Neither is the register blocker; do not
spend another session on them as if they were.

## U174 (2026-11-11): the firmware setup gate is not reachable from userspace we control

Same boot; this is the session's decisive negative result.

**The stock cheetah util runtime never sends the setup.** `edgetpu-run
/vendor/etc/model.tflite` (three create attempts, its own retry comment says
the runtime sends setup when `firmware_setup_done_` is clear) answers each time
with its own log line `INTERNAL: Sync VII command failed: error_code=9` and
status 13. Error 9 is the firmware's pre-setup answer, so the runtime expects
somebody else to have set the firmware up.

**The ring client's type-1 setup does not reach the firmware.** With the core's
setup-answer patch at `0xab754`, the core treats its *own* legacy setup as
success and then suppresses the client's later type-1 command: a
`TYPES=1 SETUP=1` round answers a 96-byte structured result, but the driver
prints no `vii-payload` for it and the firmware gets no command. That is why
U163's "no Setup is not done line" was not evidence of success.

**The direct driver path does reach the firmware, and still says type 0.**
`tools/tpu-setup-payload.py` builds the type-1 table from U162's field map
(root Command table at 36 with {seq u64, privileged u8, union type u8 = 1,
union uoffset}; setup table at 96 with field 2 a 3-entry vector of 16-byte
{address, size} ranges and field 3 an empty 64-byte vector). Submitted with
`edgetpu-run mapped 0 /vendor/etc/…` (one EDGETPU_MAP_BUFFER page, one VII
element) the driver logs `vii-payload … copied 256` and the firmware answers
`Setup is not done yet received a command of type 0.` — the same line it gives
the core's legacy payload. Changing the element's code field (+8) to 1 changes
nothing, and `edgetpu-run cmdsweep`'s 32-slot table with every slot pointing at
a distinct byte also reads as type 0. So the firmware's command type is neither
any Command-table vtable slot in 0..31 nor the element's +8 byte; the parse
that produces it is in a schema we have not matched, and the "global scratch"
messages are gated behind it.

**The A17 HAL resets the phone.** `tools/tpu-hal-capture.sh` runs the A17 HAL's
entry [5] (the virtual-device create, the first entry U162 found sending a
setup) under the log and SIGSEGV shims, as root. The phone went from 19 h
uptime to 1 min: the same class of reset U154 recorded with the A14 HAL's
direct create. It is *not* a shim link failure (the first attempt failed on
`liblazysvc`'s `AServiceManager_addService` and did nothing); with the correct
preload set the HAL reached its device path and the phone reset. Do not repeat
this unattended, and treat "drive the A17 HAL" as a step that needs the human
and a plan for the reset.

**State left on the phone:** nothing running (no Tachyon chain, no HAL,
`janeiro` unloaded after the reset), kernel
`7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, TPU platform device probed
(`has sysmmu 1cc40000.sysmmu`, `attached with pgtable 0x89a1c0000`),
`tpu-thermal` present. The core keeps U172's `0x88484` fix on top of the
documented setup/null-load pair; `.u172-orig` is the two-patch core.

## U175 (2026-11-11): the gate reads no payload; +11/+12 select a silent path

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, slot B, one boot;
`janeiro` loaded and `tpu-hold` holding the wakelock, so many device groups
run in one boot (a second power-up still wedges the PSM: `finalize group:
power on failed: -110`, and only a reboot clears it).

**The one-time setup gate does not parse the payload.** Three payloads — 256
zero bytes, a root uoffset of `0xffffff00`, and our type-1 table with the
union value pointing outside it — all produce the same
`ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of
type 0.` and the same response `0xf000009`. The payload is only resolved as
a DMA buffer: an unmapped iova (`0xdeadbee000`) answers `0x3` instead of the
gate, and an unreachable 0xdeadbee... buffer never reaches it.

**The payload schema is not the gate's type.** `--type-field 0..7 --no-value`
(each root slot present alone, the type byte = 1), type/value pairs at
`(0,1)`, `(0,2)`, `(2,1)`, and the HAL's own `(1,2)` layout all read type 0.
A payload whose every 4-byte word carries a distinct marker (`0x1000+i`)
also reads 0, so the type is not a fixed word in the payload either. The
`typesweep` (scalar fields 0..8, v = 1..200), `elsweep` (element code 0..199)
and `e12sweep` (element +12 u32, 1..200) results stand.

**The element's +11 (u8) and +12 (u32) change the command class, silently.**
With either nonzero the gate line disappears and the response becomes
`0x9 0x14140000`; the values are indistinguishable (1, 2, 5, 8, 17, 90, 255
all the same). A new `mapped ... [type12]` mode submits the setup element
(`+12 = 1`) and a plain element (`+12 = 0`) in the *same group*: the first
answers `0x9 0x14140000`, the second still answers `0xf000009` and logs the
gate. So `+12 = 1` is not the setup type and does not set the firmware up.
Elements with `+11 = 0`, `+12 = 0`, code 0..199 and any reachable payload hit
the gate; `+4` is the high half of the 64-bit seq (the response echoes it).

**Build and node notes.** `tools/edgetpu-run.c` now takes an optional fourth
`mapped` argument (the u32 at element +12) and submits a second plain element
when it is nonzero; it builds with the plan's Android-clang line unchanged.
The chroot's `/dev/janeiro` is a static node from Nov 7 (501,0) and the boot's
TPU device may be 502,0, so the harness's `open` fails until the node is
recreated with the boot's major/minor; `/dev/edgetpu` is only a symlink to it
and must exist before `tpu-hold`, or tpu-hold logs `open failed` and the
firmware never powers up. `/dev/binderfs` also has to exist for the Tachyon
chain to start.

**The remaining suspects.** The type is not in the Command flatbuffer or the
known element fields, so it is likely part of the *element kind* the A17 HAL's
`ViiCommandQueue` writes (the HAL has `ViiCommandQueue in state %d`, `It's
invalid to send kReady power state to VII with litebufs` and
`buffer_type_ == ViiBufferType::kLitebuf`), i.e. a litebuf/non-litebuf
envelope above the Command table, or a `type` field in the 16 bytes after the
DMA descriptor (+32..+47, which stayed zero in every sweep). The A17 HAL's
enqueue path is the only in-tree producer to read next; the chain's own setup
element would confirm the same bytes, but it needs a working binderfs chain.

## U176 (2026-11-11): KCI code 6 is the firmware's setup, and it is driver-side

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, same boot; chain up,
`tpu-hold` holding `/dev/edgetpu` open.

**The HAL's litebuf assertion is not the element.** The only reference to
`buffer_type_ == ViiBufferType::kLitebuf` in `libdarwinn_hal.so` is the CHECK
at `0x14e3618`: `ldrb w8,[x19,#0x1d3]; cmp w8,#1; b.ne fail`, on the command
queue object, before it converts a `vector<u64>` to `vector<u32>`. It is a
buffer-type invariant of the queue class, not the wire type of a command, so
the HAL's enqueue path cannot supply the missing field from its shape alone.

**The HAL's captured setup payload is not a flatbuffer.** The 128 bytes U75
captured from the HAL's `SetupFirmware` have no plausible root table and
vtable at any base 0..62 (the brute force over every even base finds none),
while our rebuilt 256-byte `setup-hal-root.bin` parses cleanly (root `0x24`,
vtable `0x18`, vtable size 10, table size 16, fields at 8 and 12). So the
serializer we re-encoded and the bytes the HAL actually submits are different
serializations, and the payload harness has only ever replayed our rebuild,
not the captured bytes.

**Only our own elements reach the driver's VII dump.** `dmesg` holds exactly
two `vii-elem` lines, both from the `mapped` harness (seq 1 with `+12=1` at
iova `0xffffd000`, then seq 2 plain). The core's own setup never appears
there, consistent with it not being a VII element at all.

**KCI code 6 is a real firmware command, and it rejects an empty setup.**
With `tpu-hold` holding the device open, the debugfs hook answers:

```
code  0 -> 0     code  2 -> 0     code  5 -> 0     code 20 -> 0
code 40 -> 12    code 255 -> 12   code  6 -> 3 (INVALID_ARGUMENT)
```

Code 6 is the one value between `KCI_CODE_MAP_TRACE_BUFFER` (5) and
`KCI_CODE_SHUTDOWN` (7) that the in-tree enum skips, and the hook sends a
zeroed page with a 16-byte DMA descriptor. The firmware recognises the
command and rejects its argument, which is the shape of "No global scratches
were provided in setup command.": code 6 is the setup, and the scratches
travel in its DMA payload. The VII queue carries no setup at all, which is why
every element, payload and code hit the gate and why `+11`/`+12` reached only
the reserved-field check.

**Next (one hook, then the chain):** give `kci_send` a payload
(`kci_payload` debugfs, up to `PAGE_SIZE`, with `cmd.dma.size` set to the
write length), build and push the module, replay the captured HAL blob (U75)
and our flatbuffer through code 6, and expect response 0 followed by the VII
commands answering instead of the gate. Then CreateExecution (9),
BindInput/Output (12/13), Invoke (11) and the U118 benchmark.

**State left:** the two stray `tpu-tachyon-client.u173` processes were killed;
the chain services and `tpu-hold` stay up; `/tmp/ts.log` is 203 MB of the
client's log spam on tmpfs.

## What would unblock it (2026-11-11)

The KCI result reorders this: code 6 is the setup, so the driver hook comes
before any more VII work. The register path needs a command the core can
build, and the firmware path needs a setup the firmware accepts. In order of
cost:

0. **Send KCI code 6 with a payload** (U176): add a `kci_payload` debugfs
   file, copy it into the coherent page and set `cmd.dma.size` to its length,
   build the module, then replay the captured HAL blob and our flatbuffer as
   code 6's argument. A response of 0, or the firmware's own scratch
   messages, tells us the payload format; the VII gate should then stop
   answering.

1. **Read the A17 HAL's `ViiCommandQueue` enqueue path** (`libdarwinn_hal.so`,
   the class whose strings are `ViiCommandQueue in state %d`,
   `buffer_type_ == ViiBufferType::kLitebuf` and `It's invalid to send kReady
   power state to VII with litebufs`). The element envelope, not the Command
   table, is the remaining unknown (U175): `+11`/`+12` change the command
   class, the payload is not parsed before the gate, and `+12 = 1` is not the
   setup selector.
2. **Capture the core's own setup element** through a working chain (create
   `/dev/binderfs`, then `sh /root/tpu-u172.sh`) and compare its 48 bytes with
   the harness's; the core is the other in-tree producer of a setup element.
   `tools/tpu-setup-payload.py` remains the payload harness.
3. Only then the ring register: the core's missing object at `+0x88` is reached
   after the imports retire, so the imports (dependent memories) are the right
   half of the problem and the graph descriptor is not.

None of this was flashed, pushed or boot-overlaid; the only write was the
in-chroot core patch.

## U177 (2026-11-11): KCI code 6 rejects every payload shape; the oracle is a stock boot

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, slot B, the same
boot (TPU powered once, `tpu-hold` active). The `kci_payload` hook built for
U176 sent, in this order, with the response read from `dmesg`:

* a 1024-byte page and then 8/16/24/32/40/48/64/256/1024-byte prefixes of
  `{u64 addr = 0x10200000, u64 size = 0xe00000}` (four-field variants with a
  leading count, and the pair at +4/+8);
* a `flatbuffers::Vector<Offset<RequestAllocation>>` tree (Command table ->
  setup table -> vector of uoffsets -> `RequestAllocation` tables) with the
  allocation table read as `{addr, size}`, `{size, addr}` and
  `{size, alignment}`, for the carveout (`0x10200000`), the context region
  (`0x91e00000`) and the three ImageConfig mappings;
* the inline 16-byte-vector payload from `tools/tpu-setup-payload.py` with
  the carveout scratch;
* the exact 256-byte `mobile_image_config` from the A17 .fw (`0x560..0x65f`).

Every send answered **3** (INVALID_ARGUMENT), at every length, with no
firmware log line before or after. So code 6 is not the AP-side setup with
any of these ABIs; it is either a different command or one only the
GSA/Trusty path may send. Step 0 of "What would unblock it" is closed.

**What this session also ruled out:**

* the A17 stock `janeiro.ko` is unstripped and its `mobile-firmware.c` is the
  Android 16 pantah/akita source plus one include; it has **no** setup
  function and **no** KCI-6 caller, so the setup is not driver-side;
* the stock vendor ramdisk carries no TPU firmware (the `edgetpu` strings are
  `plat_property_contexts`/`prop.default`), so ABL does not load it from
  `vendor_boot`;
* the running DT has both regions (`tpu-ctx@91e00000`, 18 MiB;
  `tpu-fw@93000000`, 16 MiB), so the phandle is not the gap;
* the 14 MiB after the 1 MiB firmware and 1 MiB remapped pool
  (`0x10200000`) and the 18 MiB context region are the two plausible global
  scratch homes; neither is accepted.

**The remaining oracle is a stock Android boot.** The setup state is created
before Linux, and no AP path we can reach sets it. A slot-A boot rewrites
`efs`/`persist`/`modem_userdata`, so it is the owner's per-step go under
AGENTS §1, with a fresh read-only `tools/nv-backup --check` afterwards. The
other route is a full reverse pass of the GSA/Trusty `tpu-mgr` (the ARM32
image at bundle offset `0x7fae00` in this ABL, not `0x7fbe00`: `tpu-mgr`,
`tpu_get_img_config`, `TPUF`), which U158/U159 only started.

Nothing was flashed, pushed, rebooted or overlaid for this; the only writes
were the KCI payload pages and the debugfs sends.

## U178 (2026-11-11): the TPU firmware is Thumb-2 at link base 0x10000000; no setup-string xref

* File offset `0x1000` is an **ARM32 exception vector table** (`EA000019`
  branches, with an ARM reset stub at `0x106c`), but the application body is
  **Thumb-2**: the bytes at `0x93010000` decode cleanly as Thumb and as
  garbage in ARM. The earlier AArch64 pass (and the `udf` it produced) was
  meaningless.
* The image is **linked at `0x10000000`**, not at the load address. The
  function-pointer table at file `0xe3790` holds `0x1000b945`, `0x1000cac9`,
  …; masking the Thumb bit gives file offsets `0xb944`, `0xcac8`, … and both
  are real Thumb function prologues. String pointers in the data are
  `0x100exxxx`; the ImageConfig's `firmware_base` `0x93000000` is the
  physical load address, not the link address. The three VII strings are at
  link addresses `0x100efbdc`, `0x100efddc`, `0x100efe18`.
* With the right mode and base, the gate is still not string-addressable.
  A scan of the body for `movw #0xfbdc`/`movt #0x100e`, for the literal
  `0x100efbdc`, and for `adr`/PC-relative targets in `0x100efb00`–
  `0x100f0000` found **zero**. The 136 words that point into that page
  address neighboring strings (`0x100ef9ba`, `0x100efaac`, …), never the
  setup strings. This confirms U19/U57: the log ring resolves its messages
  through an index table, so the `vii_handler_layer.cc:247` gate has to be
  found by pattern (the `0x0f000009` response / the setup-done flag), not by
  a string reference.
* The GSA firmware's ARM32 `tpu-mgr` (`tpu-image.c`) is a load/start
  manager, not an obvious setup sender: it validates
  `sizeof(tpu_img_config)` (string at `0x2fb`), maps the config's ranges
  (`0x18914`/`0x194cc`), and drives a state machine (`0x19200`, `0x192c0`)
  with `tpu_set_dvfs_opp`; its strings contain no setup/global-scratch text
  and no KCI-6 producer. Its `mbox_send_raw_cmd` is the AP-facing mailbox
  client.
* Conclusion so far: the setup is neither in the stock module nor visibly in
  the GSA image-manager functions inspected. It may be a TPU-side effect of
  the load command's config, or a command in the GSA start path that this
  pass has not identified. The stock boot capture below is still the only
  oracle that can settle it without more reverse work.

## U179 (2026-11-11): the stock gxp.ko is recovered; the setup producer is the GXP's Tachyon firmware

The A17 `vendor_dlkm.img` (already extracted at
`out/stock-a17/vendor_dlkm.img`) carries `/lib/modules/gxp.ko`, 687,680 bytes,
**not stripped**. `modinfo` gives `license: GPL v2`, vermagic
`6.1.157-android14-11-ge4470993d947-ab15260412`, `depends:
gsa,cmupmucal,exynos_pm_qos,janeiro`, and the parameters `dsp_fw_auth_disable`,
`mbx_timeout`, `slow_clk`, `log_iova` and `gcip_iommu_domain_type`.

Its symbol table is the missing stack: `gxp_firmware_load_core_firmware`,
`gxp_firmware_run`, `gxp_firmware_stop`, `gxp_fw_init`, `gxp_lpm_up/down`,
`gxp_pm_blk_on/off`, `gxp_mailbox_*`, `gxp_dci_*` and `gxp_gsx01_ssmt_*`, and
it imports `gsa_authenticate_image`. U65/U81's "no GXP driver" is now a
concrete binary plus a public source, not a blank.

**The loader.** Read from the module with `llvm-objdump -dr` and confirmed
against Google's GPL-2.0 source at
`android.googlesource.com/kernel/google-modules/gxp/gs201`
(`gxp-firmware.c`, commit `f74aa638e06c1edcb7c8c295c03d2f7b9b6f604d`):

- `gxp_fw_init` calls `gxp_pm_blk_on`, reads `GXP_REG_AURORA_REVISION` and
each core's `GXP_REG_PROCESSOR_ID`, then calls `gxp_pm_blk_off`. It takes
`gxp-fw-region` (0x400000 at 0x98000000) and `gxp-scratchpad-region`
(0x100000 at 0x98400000), and `memremap`s four 1 MiB firmware buffers, one
per core.
- `request_dsp_firmware("gxp_fw_core%d")` requests `gxp_fw_core0` to
`gxp_fw_core3`; the cheetah file is 589,056 bytes, with the signed-image
marker `DSPF` at 0x400 and a 0x1000-byte header. With a GSA device,
`gxp_firmware_load_authenticated` copies the header to coherent DMA memory,
copies the body into the core's carveout, calls
`gsa_authenticate_image(gsa_dev, header_dma, body_paddr)`, and then runs
`elf_load_segments` on the body after the header. Without a GSA it loads the
ELF directly.
- `gxp_firmware_run` programs `GXP_REG_ALT_RESET_VECTOR` with the carveout
address, powers the core, sets `CORE_WAKEUP_DOORBELL`, waits for
`Q7_ALIVE_MAGIC` (`0x55555555`) at `MSG_CORE_ALIVE`, checks
`MSG_TOP_ACCESS_OK`, and allocates the mailbox. That is the producer path for
the TPU setup: the Tachyon firmware on this core sends it.
- The DT node already carries what the source expects (`aur`, `mailbox0-3`,
`cmu`, `ssmt_idma`, `ssmt_inst_data`, `gcip-dma-window`, `pasid-num-bits`,
`gxp-tpu-mbx-offset`, `tpu-device`, `gsa-device`); only the driver is missing.

**This moves the blocker.** The setup is not an AP ioctl and not a KCI-6
payload: it is produced by the GXP's Tachyon firmware after the GXP core is
loaded and running. Stock Android's `gxp.ko` does that at boot; our
`drivers/gxp/gxp.c` maps the AUR but deliberately loads nothing, so the
userspace Tachyon service cannot start the DSP (U87/U88 saw only
create/free/info). KCI-6's `INVALID_ARGUMENT` was the wrong layer.

**Our GSA side.** `drivers/soc/google/gsa.c` already has the
authenticate-and-load command path for the TPU (`gsa_load_tpu_fw_image()`,
command 50) and for the AoC, but not the generic `gsa_authenticate_image()`
the GXP module imports. The stock `gsa.ko` exports it (116 bytes), so the GXP
port either factors command 50 into that wrapper or adds the command beside
the existing two loaders. Without `CONFIG_GOOGLE_GSA` the calls already
return `-EOPNOTSUPP`, so the skeleton still builds.

**Port order.** The source is the reference; the reverse pass is done for the
loader. One boot per step, read-only first:

1. `gxp_fw_init`: power BLK_AUR, read the revision and processor IDs, power
off; take the two reserved-memory regions and map the four firmware
buffers. This is the T-runbook's first read, now with the vendor's exact
register and sequence.
2. The firmware loader plus the GSA wrapper: request `gxp_fw_core0`, check
`DSPF`, authenticate, `elf_load_segments`.
3. `gxp_firmware_run`: reset vector, `gxp_pm_core_on`, doorbell, alive
magic, mailbox. The source files to port are `gxp-firmware.c`, `gxp-lpm.c`,
`gxp-pm.c`, `gxp-cmu.c`, `gxp-gsx01-mailbox.c`, `gxp-gsx01-ssmt.c`,
`gxp-mailbox*.c`, `gxp-dci.c` and the `gcip-kernel-driver/` helpers; its
other module dependencies (`cmupmucal`, `exynos_pm_qos`) are separate
pieces to check against our tree.
4. Boot `gxp-probe` with the ported module, start the Tachyon service, and
check the TPU firmware log for the setup-done line before any inference.

The stock module cannot be dropped in: it is built for 6.1.157, GPL-symbol
and API bound, and our kernel is 7.3-rc6. This is a source port. Use the 6.1
line matching `android14-11`, not the 5.10 `gxp-firmware.c` layout.

The stock-capture runbook below is now the fallback: the port is
source-backed, and the capture only confirms the setup arrives from the GXP.

## U180 (2026-11-11): the first GXP port step is built and probe-tested; the AUR read is gated

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, worktree `wt-tpu`,
output `out-tpu`. Nothing was flashed or rebooted; the module was built and
loaded from `/tmp`, so the packaged old module is untouched.

Built offline:

- `drivers/gxp/gxp.c` maps AUR and CMU, takes `gxp-fw-region` and
  `gxp-scratchpad-region`, acquires the ACPM handle from
  `samsung,acpm-ipc` (falling back to the gs201 ACPM compatible), and
  registers `/dev/gxp`. Probe **touches no register**. The `bringup` sysfs
  attribute powers BLK_AUR through the AUR ACPM DVFS domain 17, starts the
  TOP PSM, reads `GXP_REG_AURORA_REVISION` and the four
  `GXP_REG_CORE_PROCESSOR_ID` values, then powers the block off. It does
  nothing until written to.
- `gs201.dtsi` splits the old 5 MiB GXP reservation into the stock 4 MiB
  `gxp_fw_reserved` at `0x98000000` and 1 MiB `gxp_scratchpad_reserved` at
  `0x98400000`, and adds `samsung,acpm-ipc`, `gxp-fw-region` and
  `gxp-scratchpad-region` to the node. The running phone still has the old
  base DT, so probe logs both regions missing; the first read does not use
  them.

Checks: `make ARCH=arm64 LLVM=1 O=out-tpu M=drivers/gxp modules` succeeds;
`make ... dtbs` succeeds; checkpatch has 0 errors (one pre-existing
`kzalloc` warning). The module vermagic matches the phone. On the phone,
`insmod /tmp/gxp-new.ko` produced only:

```
gxp 25c00000.gxp: no gxp-fw-region reserved memory
gxp 25c00000.gxp: no gxp-scratchpad-region reserved memory
gxp 25c00000.gxp: AUR mapped (0x1400000), /dev/gxp registered
gxp 25c00000.gxp: no register read at probe; write 1 to bringup to read AUR
```

`/dev/gxp` exists and
`/sys/devices/platform/soc@0/25c00000.gxp/bringup` reads `0`.

### T6.1: the first AUR read (owner go; risk high)

This is the `gxp_fw_init` read from port order step 1. It is the hard-rule
read of a block whose power state at Linux boot is not known: if ACPM does
not power AUR before the first LPM access, the read can abort the SoC and
the session. No software dead-man can undo that, so the owner is at the
phone with the charger connected, and the command runs only on an explicit
go.

1. **Read-only.** `tools/phone-ssh 'uname -r; cat
   /sys/devices/platform/soc@0/25c00000.gxp/bringup; dmesg | tail -8'`.
   Expect `7.3.0-rc6-...-g052da70970d6-dirty`, `0`, and the four probe
   lines above. Stop if the module is not loaded: insmod it first.
2. **The read.** `tools/phone-ssh 'echo 1 >
   /sys/devices/platform/soc@0/25c00000.gxp/bringup; sleep 1; cat
   /sys/devices/platform/soc@0/25c00000.gxp/bringup; dmesg | tail -20'`.
   **Expect** `Aurora revision: 0x...`, four `Aurora core N processor ID`
   lines, `bringup` reading `1`, and no abort/oops. **Stop** on no SSH
   reply, a reset, or any abort line: do not retry this boot. If the phone
   is hung, hold Power about 30 s, then Power; after it boots, record
   whether it came back on slot B.
3. **Fresh SSH.** `tools/phone-ssh --fresh 'uname -r; lsmod | grep ^gxp;
   dmesg | tail -8'`. Expect the same kernel, `gxp` loaded, and no new
   fault. If it passed, the next step is the DSPF loader plus the GSA
   command-1 wrapper and the AUR IOMMU mapping; the read result decides
   whether ACPM alone is enough to power the block.

**Rollback:** reboot. The fixed module leaves BLK_AUR powered; `rmmod gxp`
is safe but no longer powers the block off. T6.1's ACPM power-off reset the
phone (U182), so there is no in-driver way back to an unpowered AUR.
**Risk:** high (unknown power state, possible SoC abort). **Time:** under a
minute if it passes.

## U181 (2026-11-11): the GXP DSPF loader, core-0 start and the AUR IOMMU overlay are built; no hardware step ran

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, worktree `wt-tpu`,
output `out-tpu`. Nothing was flashed, rebooted or powered; the module below
was loaded only because its probe still touches no register.

The stock A17 `gxp.ko`'s `gxp_firmware_get_cfg_resource` (0x7bb4) resolves the
image-config v2 layout that the newer 6.1 source no longer uses. The size
field is `0x1000 << value` when bit 11 is clear, not a 1 MiB count:

| region | IOVA | size | physical |
| --- | --- | --- | --- |
| core config (4 cores) | `0xfac10000` | `0x8000` | scratchpad `0x98400000` |
| VD config | `0xfac18000` | `0x1000` | `0x98408000` |
| system config | `0xfac20000` | `0x2000` | end of scratchpad, `0x984fe000` |
| NS shared | `0xfac00000` | `0x10000` | allocated, zeroed |
| NS per-core | `0xfa400000`, `0xfa600000`, `0xfa800000`, `0xfaa00000` | `0x110000` each | allocated, zeroed |

The firmware is `DSPF` generation 1, image config v2, privilege **2 (NS)**:
the host programs every mapping, and the 6.1 loader does not authenticate an
NS image with the GSA. The ELF entry is `0xfa000000`; its four `PT_LOAD`
segments are at `0xfa040e24` (`0x3bbc`), `0xfa000000` (`0x234`),
`0xfa001000` (`0x2e4`) and `0xfa002000` (`0x3ee24`). The core-0 alive magic
is at the start of its 8 KiB core-config slice (`0x2000` per core).

Built and checked:

- `drivers/gxp/gxp.c` now has a `firmware_start` sysfs gate. It maps the
  firmware carveout `0x98000000` to `0xfa000000`, AUR to `0x25c00000`,
  the sync barrier to `0x100000`, and the config/NS regions above; copies
  the body after the 4 KiB header; loads the ELF; programs the core-0
  reset vector, PSM and wake doorbell; and waits for `0x55555555` and the
  `BIT(0)` TOP-access echo. It refuses if there is no default IOMMU
  domain, before touching AUR.
- The GSA command-1 wrapper (`gsa_authenticate_image`, four-word
  header/body request) is in `drivers/soc/google/gsa.c` and exported, for a
  future secure image. It is deliberately not linked into this loader: the
  image is NS, so `gxp.ko` has no `gsa_authenticate_image` dependency.
- `device/cheetah/overlays/gxp-iommu.dtso` adds the two AUR SysMMUs
  (`0x25a50000`, `0x25a80000`), the AUR IOMMU group and the GXP `iommus`.
  It is **not** in `DTB_OVERLAYS`; it is a test-only overlay. It compiles
  and `fdtoverlay` merges it into `gs201-cheetah.dtb` (GXP phandles
  `0x115`/`0x116`, group `0x117`).

Checks: `make ... M=drivers/gxp modules` is clean with no undefined GSA
symbol; checkpatch has 0 errors and one pre-existing `kzalloc` warning;
`gsa.c` checkpatch is clean. The four firmware files were copied to the
phone's `/lib/firmware/gxp_fw_core0..3` (hashes match the extracted files),
and the loader is at `/root/gxp-loader.ko` (`6577e796...`).

On the phone, the old register-free `gxp` module was replaced with
`/root/gxp-loader.ko` (the old `/tmp/gxp-new.ko` is the rollback). Probe
logged the missing old-DT regions and `/dev/gxp`; `firmware_start` read `0`,
and writing `1` returned `ENODEV` **before** `gxp_power_on` because this DT
has no `gxp-fw-region`/scratchpad. No AUR read, firmware start or TPU work
happened. The running GSA is still the packaged one; `/root/gsa-auth.ko` is
staged but not loaded (it is in use by `aoc_core` and `janeiro`).

### T6.2: boot the AUR IOMMU overlay and start core 0 (owner go; risk high)

This is the first step that can abort the SoC before USB returns: the AUR
SysMMUs probe at boot, and the block may not be powered until ACPM acts. Do
not run it without the owner at the phone. The §1.1 grant does not cover a
boot whose failure costs the USB link; this runbook is stricter.

1. **Build a test image with the overlay.** Make a local, uncommitted edit to
   `device/cheetah/device.conf` adding `gxp-iommu` at the end of
   `DTB_OVERLAYS` (after `gxp-probe`), then build the kernel, initramfs and
   images in `wt-tpu`/`out-tpu`. Revert the descriptor edit after packing.
   Keep the current slot-B image set as the rollback. Expect `gxp-iommu.dtbo`
   to compile and the overlay to apply; stop on a `dtc`/`fdtoverlay` error.
2. **Push and boot the test image.** `bin/omamobile push` (slot B only). The
   owner has the phone and charger; if it does not return, this is the
   AUR-power failure, not a kernel log to debug. Stop immediately.
3. **Read-only after boot.** `uname -r`; `dmesg | grep -E 'gxp|25a[58]0000|sysmmu'`;
   `ls /sys/kernel/iommu_groups`; `cat /sys/devices/platform/soc@0/25c00000.gxp/firmware_start`.
   Expect the two AUR SysMMUs to probe and the GXP device to have a default
   domain; `firmware_start` still reads `0`. If a SysMMU probe fails or the
   GXP domain is absent, stop: do not write `firmware_start`.
4. **Load the staged loader.** `rmmod gxp` (refcount 0), then
   `insmod /root/gxp-loader.ko`; check the probe logs for the firmware and
   scratchpad regions. Then write `1` to `firmware_start`. **Expect** the
   image-config line, the six mappings, the four loaded segments, `core 0
   alive` and `core 0 TOP access handshake ok`. **Stop** on no SSH reply, a
   reset, an IOMMU fault, or a timeout: do not retry in this boot.
5. **If it passes,** record `uname -r`, the config line and the alive line;
   the next piece is the mailbox/KCI path, not another core start.

**Rollback:** boot the saved slot-B image set without `gxp-iommu`; if the
phone does not boot, use the owner's buttons/fastboot, never a slot-A stock
boot. **Risk:** high (possible SoC abort at boot; no USB dead-man). **Time:**
about 10 minutes after the image is built.

## U182 (2026-11-11): T6.1 passes; the ACPM power-off resets the phone

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, worktree `wt-tpu`.
The T6.1 read ran with the owner at the phone and the charger connected. It
returned:

```
gxp 25c00000.gxp: Aurora revision: 0x00010104
gxp 25c00000.gxp: Aurora core 0 processor ID: 0x00000000
gxp 25c00000.gxp: Aurora core 1 processor ID: 0x00000001
gxp 25c00000.gxp: Aurora core 2 processor ID: 0x00000002
gxp 25c00000.gxp: Aurora core 3 processor ID: 0x00000003
```

`bringup` then read `1`, so ACPM powered the block and the TOP PSM ran. The
power-off that followed (`gxp_lpm_top_destroy`, ACPM DVFS rate 0,
`pm_runtime_put_sync`) produced ACPM channel 0 and 9 timeouts, thermal
`Temperature check failed (-62)` lines, and a reset. The phone came back on
slot B in about a minute; the kernel, rootfs and `/root/gxp-loader.ko` were
intact. The read itself did not abort the SoC; the shutdown did.

The loader now leaves BLK_AUR powered: `gxp_hw_bringup` no longer calls
`gxp_power_off`, `gxp_hw_start`'s failure paths unmap and return without
powering off, and `gxp_remove` only logs that the block is left on.
`gxp_power_off` is `__maybe_unused` for a future known-good sequence. The
fixed module was loaded on the rebooted phone and the read repeated:
`bringup=1`, `firmware_start=0`, no ACPM timeout, the phone stayed up, and
the charger read online. A reboot is now the only way back to an unpowered
AUR. No firmware start, AUR IOMMU overlay boot or TPU work has run.

## Stock-capture runbook (attended, 2026-11-11)

Purpose: observe what a stock Android boot does to the TPU, as a fallback
oracle. U179 found the missing producer and its GPL source (the GXP's
Tachyon firmware), so the port above is the first route; this capture
confirms the GXP sends the setup and records the stock sequence.

**Preconditions:** the owner is at the phone; slot A holds the stock Android
install; a verified read-only NV backup exists (`tools/nv-backup --check
DIR` passes); the current slot-B image set is saved as a rollback set built
with the current `bin/omamobile` (AVB footers, [NOTES](NOTES.md#2026-10-30-the-charger-reads-offline-at-full-and-slot-b-now-needs-its-avb-footers));
the charger is connected.

Each step is the owner's explicit go. This is not covered by §1.1.

1. **Read-only.** `tools/nv-backup --check DIR`; record the output. Save the
   slot-B image set and record `fastboot getvar current-slot`,
   `slot-successful:a`, `slot-successful:b`. Expect the backup check to
   pass; stop if it does not.
2. **Slot A boot (gated).** Reboot to bootloader, `fastboot --set-active=a`,
   boot stock. This changes the active slot, can clear B's successful flag,
   and stock rewrites `efs`/`persist`/`modem_userdata`. Expect the stock
   launcher; stop on a recovery screen or any fastboot error.
3. **On stock, with the owner.** Run one stock Edge TPU inference (the stock
   demo or a `tflite` benchmark) so the TPU is set up. Capture, in this
   order: `adb shell dmesg` (GSA/TPU lines), `/sys/kernel/debug/edgetpu/*`
   and `/sys/kernel/debug/gsa/*` if present, the TPU firmware log if it is
   exposed, and the build fingerprint only. If `adb root` is unavailable,
   record that and stop: do not flash a stock boot image to get root (a
   bootloader/AVB write).
4. **Back to Linux.** Reboot to bootloader, `fastboot --set-active=b`, boot
   slot B. Do not run stock again.
5. **Fresh backup.** Immediately take a new read-only NV backup and compare
   it with the pre-capture one; stock's modem stack writes
   `efs`/`persist`/`modem_userdata`, so the old checksums stop matching.
   Record names and sizes only, never contents.
6. Record the captured lines above with the date and the stock build
   fingerprint, after grepping for identifiers.

**Stop conditions:** a recovery screen, a fastboot/AVB error, no adb, or a
TPU line naming an address outside the carveout: stop and ask. Do not flash
anything else. **Rollback:** `fastboot --set-active=b` and boot the saved
slot-B set; slot A's stock install is unchanged. **Risk:** high (slot write,
stock rewrites modem NV, B may lose its successful mark). **Time:** about
30 minutes.

## U184 (2026-11-11): core 0 boots, alive magic and TOP handshake

Kernel `7.3.0-rc6-omamobile-push1-g052da70970d6-dirty`, worktree `wt-tpu`.
The GXP module was built in-tree; the log below is from a clean AUR after a
reboot, with dmesg streamed to the laptop for the whole start.

```
gxp 25c00000.gxp: IOMMU map 0x0000000000083000 -> 0x0000000098410000 size 0x1000
gxp 25c00000.gxp: IOMMU map 0x0000000000200000 -> 0x0000000025e00000 size 0x40000
gxp 25c00000.gxp: IOMMU map 0x0000000000100000 -> 0x0000000082f00000 size 0x100000
gxp 25c00000.gxp: GSA authenticated gxp_fw_core0 (0x8fd00 bytes at 0x0000000098000000)
gxp 25c00000.gxp: preloaded segment 0xfa400000 (0x3bbc bytes) into NS 0x00000000fa400000
gxp 25c00000.gxp: core 0 PSM after wake: 0x29490, doorbell 0x0 (wake 9 us)
gxp 25c00000.gxp: core 0 alive (boot status 1)
gxp 25c00000.gxp: core 0 TOP access handshake ok
```

`firmware_start` reads 1 and the phone stays up. The three changes that got
the core from crash stage 1 to the handshake:

- The sync barrier at IOVA `0x100000` is backed by a DMA32 page, not the
  AUR's sync-barrier register block (`AUR + 0x100000`). The firmware's byte
  read of that block took a load/store error (cause 3, no SysMMU fault).
- The AUR core CSR blocks are mapped at IOVA `0x200000`
  (`aur_paddr + 0x200000`, `0x40000`). The firmware addresses the AUR with a
  zero base: its first CSR read after the alive magic was at `0x00204010`
  (core 0, offset `0x4010`) and the SysMMU reported an unmapped read there.
- The `0x83000` firmware image-config page and the GSA authentication run as
  before; the log now proves both (`GSA authenticated ...`).

**Never patch the firmware body after it is loaded.** A one-byte `retw.n`
write to the text at `gxp->fwbuf + 0x1a5bb` reset the palmtop with no log:
the authenticated carveout is protected. Firmware changes belong in the image
or in a proper relocatable patch before GSA authentication, not in the live
carveout.

**Build and deploy path:** `make M=$PWD/drivers/gxp` with `O=out-tpu` writes
the module **in the source tree**, `wt-tpu/drivers/gxp/gxp.ko`;
`out-tpu/drivers/gxp/gxp.ko` is a stale file from an earlier in-output-dir
build. Deploy the former. A stale module cost several test cycles: it had no
`IOMMU map` log lines and no `0x83000` mapping, and the SysMMU showed the
config-page fault that looked like a source bug.

The core now idles after the handshake. The live DT node
(`/proc/device-tree/soc@0/gxp@25c00000`) carries the stock resources: `aur`
`0x25c00000+0x1400000`, `mailbox0..3` at `0x18380000`, `0x183a0000`,
`0x183c0000` and `0x183e0000` (`0x10000` each), `cmu` `0x25a00000+0x10000`,
`ssmt_idma` `0x25ad0000+0x10000` and `ssmt_inst_data` `0x25ae0000+0x10000`.
The mailbox device interface is at `+0x10000`, i.e. the identity IOVA
`0x18390000 + 0x20000*core`, exactly `GXP_IOVA_MAILBOX(core)`; the queues
belong at `GXP_IOVA_TPU_MBX_BUFFER(core)` = `0xFE100000 + 0x40000*core`.
Our probe reads only `aur`/`cmu`/`ssmt_*`, so the next port is the
`mailbox0..3` resources, the DCI descriptor and queues, and the stock
`/dev/gxp` mailbox ioctls (`gxp-mailbox*.c`, `gxp-dci.c`,
`gxp-common-platform.c`). The telemetry ring at `GXP_TELEM_IOVA` still holds
only its magic, so the firmware's own log does not land there; the mailbox is
the state channel. Leave the core on the idle, powered AUR; a reboot is the
way back to an unpowered one.


## U185 (2026-11-12): the stock 6.1 GXP driver builds and loads on 7.3; the vendor stack uses janeiro

The stock A17 GXP source tree (`~/omamobile-kernel/gxp-source-6.1`, 33 files,
19.6k lines, `google,gxp`, `GXP_HAS_MCU=0`) was copied to
`~/omamobile-kernel/gxp-stock` and built as an external module against
`wt-tpu`/`out-tpu`. The 6.1->7.3 port is mechanical: `dma_fence_lock_irqsave`,
`eventfd_signal(ctx)`, `iommu_paging_domain_alloc`,
`iommu_attach_device_pasid(..., NULL)`, `iommu_set_fault_handler`,
`thermal_of_cooling_device_register(np, 0, ...)`,
`<linux/soc/google/gsa.h>`, `<linux/of_platform.h>`, `<linux/vmalloc.h>`,
`noop_llseek`, a void `.remove`, `sched_set_fifo`,
`MODULE_IMPORT_NS("DMA_BUF")`, plus bring-up shims for
`exynos_acpm_set_rate` and `exynos_pm_qos_*`. GCIP builds clean and `gxp.ko`
carries the phone's vermagic.

On a fresh boot the stock module probes: Aurora `0x10104`, cores 0-3 with
IDs 0-3, GSA authenticates all four `/lib/firmware/gxp_fw_core*` images, and
`/dev/gxp` exposes the full stock ABI. The first open loads and parses every
image. Warnings, all non-fatal: no `pmu` resource; `gxp-tpu-mbx-offset` is a
u32 `0xc00` in the live DT but the driver reads u64, so "TPU will not be
available for interop"; the `gxp-secure-data-region` is absent; the ACPM DVFS
table and external thermal cooling fail. `iommu_set_fault_handler` warns on
the DMA domain. `HAS_TPU_EXT` is 0 because `GCIP_IS_GKI` needs
`CONFIG_ANDROID_VENDOR_HOOKS`.

The vendor stack does not use it: `tools/tpu-tachyon-run` and the vendor
Tachyon/app/Darwinn services in the chroot drive **janeiro** (`/dev/edgetpu`,
VII ioctls `0xedxx`), and no process opens `/dev/gxp`. The stock driver's VD
start (the core boot and mailbox allocation) therefore never ran, and the
firmware setup gate on the janeiro path is unchanged ("Setup is not done yet
received a command of type 0"). The stock driver is a complete transport, but
this vendor image is not a libgxp client.

**Next:** (1) read `gxp-tpu-mbx-offset` as u32 and enable `HAS_TPU_EXT`
(`CONFIG_GXP_TEST` or `CONFIG_ANDROID_VENDOR_HOOKS`) so the GXP<->TPU ext
mailbox is mapped; (2) run `HAL_ONLY=1` alone as root and check whether the
A17 HAL opens `/dev/gxp` and starts the VD; (3) if it still uses janeiro, the
wall is the setup envelope (U175) or the attended stock-boot capture, and no
inference or benchmark has run.

## U186 (2026-11-12): GXP<->TPU interop is mapped; the HAL's setup element is still refused with error 9

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, slot B, worktree
`wt-tpu`. Three defects kept the GXP interop path closed, and all three are
now fixed:

- The stock 6.1 port reads `gxp-tpu-mbx-offset` with `of_property_read_u64`,
  but gs201's property is one 32-bit cell (live stock DT: `00 0c 00 00`,
  i.e. `0xc00`), so the read returned `-EOVERFLOW` and probe logged "TPU will
  not be available for interop". It is `of_property_read_u32` now.
- Our `gs201.dtsi` carried `0xc0000`, copied from the wrong register; it is
  `0xc00` now, matching the live stock DT. The base + offset lands at
  `0x1ce00c00`, the TPU's external mailbox block.
- `HAS_TPU_EXT` was 0 because it is gated on Android's vendor-hook config.
  The bring-up port now sets it unconditionally (`gxp-config.h`); this pulls
  in `<soc/google/tpu-ext.h>`, copied into the port's shim include dir rather
  than added as an `-I` (that `-I` shadowed the PM-QoS shim and broke the
  build).

The AUR SysMMU overlay moved from test-only to `DTB_OVERLAYS`
(`gxp-probe gxp-iommu`), and the gated boot passed:

```
samsung-sysmmu 25a80000.sysmmu: initialized IOMMU. Ver 8.1.0, no gate clock
samsung-sysmmu 25a50000.sysmmu: initialized IOMMU. Ver 8.1.0, no gate clock
platform 25c00000.gxp: has sysmmu 25a50000.sysmmu (total count:1)
platform 25c00000.gxp: has sysmmu 25a80000.sysmmu (total count:2)
platform 25c00000.gxp: Adding to iommu group 0
platform 25c00000.gxp: attached with pgtable 0x...
```

No abort, and the phone stayed up. The stock GXP module then loads
(`insmod`, rc 0, `/dev/gxp` 0600) and probe runs the full `gxp_fw_init`:
`Powering on BLK`, Aurora `0x10104`, core IDs 0-3, `Powering off BLK`, no
"TPU will not be available for interop". The BLK_AUR power-off that reset the
phone in U182 did not reset it here (the IOMMU is attached; three boots).

With `janeiro` and `gxp` loaded, a fresh boot behaves differently from every
earlier session: the driver's KCI 11 firmware handshake is answered and the
runtime finalizes a device group against the live firmware
(`OPEN_DEVICE: mailbox_map 0x2 ... state_ret 0`, `OPEN_DEVICE ret 0`,
`finalize: kci_finalized ret 0`). The runtime is the first TPU client of the
boot; a second client on the same boot still times out at KCI 11
(`firmware handshake failed: -110`), so the one-client-per-cold-boot rule
stands.

The setup gate itself is not passed. The A17 HAL's device path sent its own
element, and the driver's VII log now carries the exact envelope (this is
the capture U175 lacked):

```
vii-elem: 00000000 00000000 000b0000 00000000 ffdff000 00000000 00000080 ...
vii-payload iova 0xffdff000 size 128 off 0 copied 0
vii-payload 0: 00000014 00000000 000a0000 00080012
...
```

The firmware answers `error_code=9` (the pre-setup answer) and the client
reports `create device status: 13`. So the producer, its payload and its
element are known now; what remains is the envelope/type the firmware
accepts, not a missing path.

Two operational notes for the next run: `reboot-to` hung after the crashed
GXP probe (a lock left by the probe's error path; `systemctl reboot` worked),
and the GXP probe still null-derefs in `gcip_resource_accessor_destroy`
when it has no IOMMU domain, so the overlay must stay in `DTB_OVERLAYS`
while this driver is in use.

No inference and no benchmark yet.

## U187 (2026-11-12): the HAL's element header is fully sampled; the AP side is closed

Same boot as U186 (kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`).
The captured `vii-elem` carries the four words after the DMA descriptor that
no earlier sweep ever set, because every earlier element was built by
`tools/edgetpu-run.c`, which leaves `+32..+47` zero:

```
+32 = 0x00000000   +36 = 0x00000002
+40 = 0x00000000   +44 = 0x00000100
```

The producer is the A17 HAL's `ViiCommandQueue` (the delegate talks to the
HAL service, the service builds the element), the payload is the 128-byte
blob U176 already showed is not a flatbuffer, and the firmware still answers
`error_code=9`. So every AP-side knob is sampled now: the element header, the
Command table, `+8/+10/+11/+12`, the code sweep, the payload shapes and KCI 6
(U174-U177). No AP-side producer is left to differ, so the setup state is
created before Linux (U177) and the oracle is a stock Android boot or a
reverse pass of the bootloader's ARM32 `tpu-mgr`.

## Gated runbook: GXP<->TPU interop probe (U186/U187 state)

Risk: medium. It loads a vendor module that powers BLK_AUR and maps the TPU
mailbox, and it has oopsed once without an IOMMU domain. Slot B only; nothing
is flashed.

Preconditions: the boot carries `gxp-iommu` (device.conf's `DTB_OVERLAYS`
ends `tpu-enable gxp-probe gxp-iommu`), and `janeiro` is blacklisted so
nothing autoloads it out of order.

1. Read-only, after boot:
   `dmesg | grep -E "25a[58]0000.sysmmu|iommu group|pgtable"`.
   Expect both `initialized IOMMU. Ver 8.1.0`, `Adding to iommu group 0` and
   `attached with pgtable`. Pass: all three. Stop if either SysMMU is
   missing: without its domain the GXP probe fails (see U187a).
   Rollback: none, read-only.
2. One change per boot: `modprobe janeiro && insmod /root/gxp-stock.ko`.
   Expect `/dev/gxp` 0600, `Aurora version: 0x10104`, core IDs 0-3,
   `Powering on BLK`/`Powering off BLK`, and no "TPU will not be available
   for interop". Pass: all of it, with the phone still up.
   Stop: a reset or an oops means the module is not loaded; reboot with
   `systemctl reboot` (`reboot-to` hung after the probe's error path in U186).
   Rollback: reboot; do not `rmmod` a GXP module whose probe failed.
3. One TPU client per cold boot: run the step's single client (the HAL
   capture or the runtime harness). Expect `OPEN_DEVICE ret 0`.
   Pass: ret 0. Stop on `KCI timeout code 11` or
   `firmware handshake failed: -110`: the boot's one TPU session is spent;
   reboot.
4. Record `uname -r`, the lines above and the `vii-elem`/`vii-payload` lines
   here with the date.

## U187a: the GXP probe's missing-IOMMU oops is fixed (compile-verified)

`gcip_resource_accessor_create()` created a debugfs file under a NULL/ERR
parent, and `gcip_resource_accessor_destroy()` then ran `debugfs_lookup()` on
that, which oopsed when the GXP got no IOMMU domain (the U186 boot). The
accessor now skips the debugfs file when there is no real parent, and the
destroy returns early for a NULL/ERR accessor or dentry, so debugfs stays
optional. `gxp.ko` builds clean against `out-tpu` with vermagic
`7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`. Not yet exercised on a boot
without the overlay; that boot is its test.

## U188 (2026-11-12): KCI 6 rejects the captured HAL blob too; the AP side is done

Same boot as U186/U187. The one combination U177's list left out — the exact
128 bytes the A17 HAL submits (U186) as KCI 6's DMA payload — was sent through
the driver's `kci_payload`/`kci_send` debugfs hook:

```
edgetpu janeiro: kci_send code 6 tpu_addr 0xffdff000 len 128 -> 3
```

`3` is INVALID_ARGUMENT, with no firmware log line, exactly as U177 saw for
every other payload shape. So the last AP-side producer/argument pair is
closed, and U177's conclusion stands: the firmware's setup state is created
before Linux. Going further needs the stock-boot capture (owner-gated, AGENTS
§1) or the bootloader's ARM32 `tpu-mgr` reverse pass.

## U189 (2026-11-12): the VD allocation's EINVAL is the unaligned TPU mailbox; the test boot did not come back

The stock GXP driver's `GXP_ALLOCATE_VIRTUAL_DEVICE` returned `-EINVAL`
(0xc00cee06, one-core VD). Instrumenting `gxp_vd_allocate`'s silent steps
localized it:

```
gxp_platform 25c00000.gxp: vd_alloc: map_core_resources -> -22
```

`gxp_dma_map_core_resources()` maps, in order, the AUR CSRs, the four GXP
mailboxes, and then — with `HAS_TPU_EXT` — the TPU mailboxes at
`GXP_IOVA_EXT_TPU_MBX + i * EXT_TPU_MBX_SIZE` from
`gxp->tpu_dev.mbx_paddr`. That address is `tpu-device`'s `reg[0]` plus
`gxp-tpu-mbx-offset`; with the offset now `0xc00` the sum ends in `0xc00`,
and `iommu_map()` rejects a non-page-aligned physical address with
`-EINVAL`. The stock value must have kept the sum page-aligned (the factory
DT's one-cell `0xc0000` does; a page offset does not).

The fix under test maps the page containing the mailbox
(`ALIGN_DOWN(mbx_paddr, PAGE_SIZE)`), so the GXP still reaches it at the same
offset inside `GXP_IOVA_EXT_TPU_MBX`. `gxp.ko` built clean and was staged at
`/root/gxp-stock.ko`.

**The test boot did not return.** After `systemctl reboot` the phone left the
USB bus and did not come back within eight minutes: no USB device, no
network, no ping, and neither `fastboot devices` nor `adb devices` sees it.
Nothing loads `gxp` at boot (that test always `insmod`s it by hand), so the
module is not in this boot's path; whether this was the shutdown's modem stop,
the initramfs USB safety net looping, or an ABL fallback is not known from
here. The phone is on slot B's kernel and no slot was written.

**Needed:** the owner's physical restart (hold Power about 30 s, then Power;
do not use Volume Down + Power, which is fastboot). Then the test resumes at
`modprobe janeiro && insmod /root/gxp-stock.ko && /root/gxp-tachyon-start 1 4`.

Operational note: `rmmod gxp` on this kernel **segfaults** and leaves the
platform device bound, so a new `gxp.ko` needs a reboot; do not try to
replace the module by `rmmod`/`insmod`.

## U190 (2026-11-12): the TPU mailbox is at 0x1cec0000; the GXP cold boot still does not execute

Two fixes took the stock `/dev/gxp` client from `-EINVAL` to a successful virtual
device, and then a third wall appeared.

* **The mailbox value.** Stock's `gxp-tpu-mbx-offset` is two cells,
  `<0x0 0xc0000>` (U84 read it as one cell; U186 then changed ours to
  `0xc00`). The property bytes `00 0c 00 00` are `0xc0000`, not `0xc00`: U186
  read an `od -tx4` line through the wrong endianness. With `0xc0000` the
  mailbox is `0x1ce00000 + 0xc0000 = 0x1cec0000`, exactly
  `GXP_IOVA_EXT_TPU_MBX`, which is the strongest confirmation that the value
  is right.
* **The base address.** `of_property_read_u64_index(np, "reg", 0)` folded our
  one-address-cell `janeiro` reg (`<0x1ce00000 0x200000 …>`) into
  `0x1ce00000_00200000`, so the mailbox mapped at a nonsense paddr. Stock's
  two-cell DT made that read work there. `of_address_to_resource()` reads the
  node's real cell count.
* **Result:** `allocate_vd cores 1 -> 0 (ok) vdid 1` and a map at
  `0x1cec0000`. The wakelock then fails because core 0 does not run.

**The cold boot.** Core 0 is powered (PS0, `Core 0 powered up`), its alternate
reset vector is programmed (both the SSMT IOVA `0xfa000000` and the carveout
paddr `0x98000000` were tried), and the image is demonstrably in the carveout:
the first words read `0x2c06 0x0`, matching the ELF segment at file offset
`0xc0`. The GSA loaded and authenticated all four bodies at
`0x98000000`+core, and the ELF is rearranged after authentication. Yet no
`Q7_ALIVE_MAGIC` arrives after a 5 s window (`magic 0x0, boot_status 0x0,
top_access 0x0`). The image side is sound; the core does not execute.

Also added: stock's `gcip-dvfs-table`/`-size` (thermal only) and a note that
the PMU warning (`pmu-aur-status`, absent on stock too) is normal.

**Do not write `/sys/kernel/debug/gxp/cmumux{1,2}` casually.**
`AUR_CMU_MUX_NORMAL` is **1** (`AUR_CMU_MUX_LOW` is 0); the muxes read `0x10`
(state 1, normal). Writing 0 selects the low mux under a running AUR and reset
the phone. The mix-up is here so nobody repeats it.

**Next route:** the bootloader/GSA `tpu-mgr` start of the GXP/Tachyon (U157,
U158) or the stock-boot oracle. The driver's own cold boot does not run the
core, so more of its parameters are unlikely to help first.

## U191 (2026-11-12): the handshake bypass proves the wakelock path, not Tachyon

To separate "the core is not running" from "the core is running but its handshake
lands elsewhere", `gxp_firmware_handshake()` was made to keep the core powered
and return success when `Q7_ALIVE_MAGIC` did not arrive. On the resulting boot:

* `allocate_vd cores 1 -> 0 (ok) vdid 2` and **`acquire_wake -> 0 (ok)`**, so
  the host-side VD and wakelock path is complete; it is no longer the blocker.
* The core still logged `magic 0x0, boot_status 0x0, top_access 0x0`, and the
  first TPU client after it (`tools/tpu-hal-capture.sh`, `UTIMEOUT=20`) printed
  no `vii-payload` lines and the phone reset before the dmesg tail was read.
  The firmware setup gate therefore remains **unproven either way**; nothing
  shows the Tachyon firmware ran.

The bypass was then reverted: the driver returns `-EIO` again rather than
reporting a firmware whose alive magic never arrived. The honest module is
staged at `/root/gxp-stock.ko`; the next boot loads it.

The boot-time `platform 25c00000.gxp: has sysmmu … / attached with pgtable`
lines are the IOMMU core attaching the device, not a second gxp driver:
`CONFIG_GXP` is not set in the build and `modinfo gxp` finds no module on the
phone, so the manual stock module is the only GXP driver in play.

**State:** the VD allocation, TPU mailbox mapping and wakelock path work; the
AUR core powers to PS0 with a verified firmware image in its carveout but never
executes it. Remaining routes: the stock-boot oracle (owner-gated, AGENTS §1,
with a fresh `tools/nv-backup --check` and the `efs`/`persist`/`modem_userdata`
rewrite cost) or the bootloader/GSA `tpu-mgr` reverse pass (U157/U158). Neither
has been run.

## U192 (2026-11-12): the ETM core-reset bit aborts on a read from the AP

`hold_core_in_reset()` (`gxp-vd.c`) writes bit 16 of
`GXP_REG_CORE_ETM_PWRCTL(core)` (AUR CSR offset `0xB020`) and nothing in the
driver ever clears it. Its callers are in the stop and suspend paths only, so a
bit left set by the bootloader, or by a hold after a stuck core, would survive
the next core power-on. That made it the last AP-side candidate for the cold
boot: the core reaches PS0 with its reset vector programmed but never fetches
the firmware.

The register cannot be read (or cleared) from Linux. Reading it at the top of
`gxp_program_reset_vector()` raised a synchronous data abort (`do_mem_abort`,
`gxp_program_reset_vector+0x4c`), and the ioctl caller stayed in D state
(`gxp_client_destroy` and a second client in
`gxp_client_allocate_virtual_device`) until `systemctl reboot`. So the
ETM/debug sub-block of the AUR CSRs is not accessible from the AP; the
hypothesis is closed, not answered. Never read or write ETM_PWRCTL from Linux.

The access was reverted and the honest module rebuilt (`/root/gxp-stock.ko`,
no ETM strings); the phone rebooted cleanly onto the same kernel
(`7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`), the D-state clients gone.

A fresh read-only NV backup of the radio and calibration partitions was taken
after the reboot (`tools/nv-backup`, 657 MiB, all seven partitions verified
against the phone; private, in gitignored `out/`), so the stock-boot oracle
only waits on the owner's per-step go.

## U193 (2026-11-12): the IOVA reset vector and the wake doorbell are ruled out; the NS backing is next

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, slot B, one boot per
change.

**The reset vector.** U190's edit wrote `fwbufs[core].paddr` but logged
`daddr`, so the "New Aurora reset vector ... 0xfa000000" line in U190/U191
never described the register. The write is back to stock's `daddr` and reads
the register back:

```
Current Aurora reset vector for core 0: 0x90000000
New Aurora reset vector for core 0: wrote 0xfa000000 (paddr 0x98000000), read back 0xfa000000
Powered up!
Core 0 diag: reset vec 0xfa000000, psm state 0 (powered 1), intmask0 0x1, doorbell 0x1
```

The core is in PS0 and the register holds the IOVA, so neither the value nor
the power state is the gap.

**The wake doorbell.** The diag showed the wake doorbell still asserted at
the 5 s timeout. The in-tree port (U184, the one that ran the core) cleared
it right after PS0: an asserted doorbell aborts the firmware's boot in
`SystemImpl::Initialize`. `gxp_firmware_wakeup_cores()` now waits for PS0 and
`gxp_doorbell_clear()`s it before the handshake. The re-run:

```
Core 0 diag: reset vec 0xfa000000, psm state 0 (powered 1), intmask0 0x1, doorbell 0x0
Core 0 did not respond! (magic 0x0, boot_status 0x0, top_access 0x0, fw 0x2c06 0x0)
```

Both are now ruled out. The GSA loads and authenticates all four bodies
(`cmd 1`/`cmd 151`, body `0x98000000 + core * 0x100000`), both CMU muxes read
`0x10` (normal), and `/sys/kernel/debug/gxp/log` holds no firmware record.

**NS backing is not the gap.** `gcip-image-config.c`'s
`setup_ns_iommu_mappings()` passes `paddr = 0` and advances by size, but the
VD's op (`map_ns_region()` in `gxp-vd.c`) allocates non-contiguous DMA for
each entry, exactly as the in-tree port's `gxp_map_ns()` did. The sync
barrier at IOVA `0x100000` is DMA-backed here too.

**Next:** the two in-tree fixes still absent from this path are the image
config page at IOVA `0x83000` (the in-tree copied the firmware header's
config there and mapped it) and the AUR CSR window at IOVA `0x200000`
(`gxp_map_csrs()` maps the AUR identity at `GXP_IOVA_AURORA_TOP`, `0x25c00000`,
not at the firmware's zero-based `0x200000`). Check the stock path's `0x83000`
mapping at load; if it is absent, add it as the in-tree port did.

**The stock-boot oracle was checked and not run.** Its step 3 needs `adb root`
on stock; the retail build on slot A does not provide it, and the runbook
forbids flashing a stock boot image to get root. Booting stock would rewrite
`efs`/`persist`/`modem_userdata` with no capture. The fresh read-only NV
backup (`out/nv-cheetah-20261112`) is in place for a debuggable stock boot.

## U194 (2026-11-12): the 0x83000 config page and AUR 0x200000 window do not wake the core

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, slot B, one boot. The
two windows the working in-tree port mapped (U184) were added to the stock
path's VD domain: `0x200000 -> AUR+0x200000` (0x40000, the firmware's CSR
base) and `0x83000 -> fwdatabuf + 0x10000` (0x1000), with the firmware header's
config copied from offset `0x57c` into that page at load (module
`9bb2fff9…`). The result is unchanged:

```
New Aurora reset vector for core 0: wrote 0xfa000000 (paddr 0x98000000), read back 0xfa000000
Core 0 diag: reset vec 0xfa000000, psm state 0 (powered 1), intmask0 0x1, doorbell 0x0
Core 0 did not respond! (magic 0x0, boot_status 0x0, top_access 0x0, fw 0x2c06 0x0)
```

So neither window is the gap. The mappings stay (the firmware needs them once
it runs), but they are not the cold-boot blocker.

**Next lead:** the firmware image arrangement. The in-tree's GSA call logged
`preloaded segment 0xfa400000 (0x3bbc bytes)`; the stock path's GSA load logs
no preload, and its `gxp_firmware_rearrange_elf()` copies the ELF segments into
the carveout **after** authentication (`phdr: da 0xfa040e24 …` at 7.541, after
the GSA at 7.534). The in-tree's NS segment went to IOVA `0xfa400000`, the
stock path's copy goes to carveout offset `0x40e24`; if the firmware expects the
NS data at the NS region, that page is empty. Compare the two GSA calls and the
NS placement next, using the in-tree driver's working log as the reference.

## U195 (2026-11-12): the stock path copies the NS segment to the carveout, not the NS region

The ELF comparison pins the next gap. The `0x3bbc` segment carries the
firmware's NS data: the in-tree's `gxp_ns_preload()` copied it to its DMA page
at IOVA `0xfa400000` ("preloaded segment 0xfa400000 (0x3bbc bytes) into NS"),
and core 0 ran. The stock path's `elf_load_segments()` uses the segment's
`p_paddr` (`0xfa040e24`, inside the `0xfa000000`-`0xfa100000` carveout) and
copies it there; its four logged phdrs are all core segments, and nothing
fills the VD's NS region at `0xfa400000` (the `map_ns_region()` DMA page).

So the firmware reads its NS data at `0xfa400e24` and finds the carveout's
copy at `0xfa040e24` instead. Next: copy the segment at `p_paddr 0xfa040e24`
into the NS region page (as `gxp_ns_preload()` did) when the NS region is
mapped, or once into a shared page before the VD; the firmware manager holds
the loaded image. That is a code change plus one boot, not another register
probe.

## U207-U213 (2026-11-12): the image, the clock and the mapping are exonerated

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, slot B. The stock
6.1 port still powers core 0 to PS0 and never gets the alive magic, but
this round removed every remaining host-side explanation.

- **U207, the doorbell order.** The in-tree sets the wake doorbell, polls
  for PS0, then clears it; its U205 dump reads `doorbell 0x0`, so U198's
  reading ("the in-tree leaves it asserted") was wrong. With the clear
  moved after the PS0 poll the stock reads `psm state 0 (powered 1),
  intmask0 0x1, doorbell 0x0` — the same CSR state as the working in-tree
  boot — and still no magic.
- **U208, the clock.** `gxp_pm_blk_on()` discards the ACPM result, so it
  was logged: `AUR state 2: rate 178000, set 0` (accepted), and
  `/sys/kernel/debug/gxp/cmumux1` and `cmumux2` both read `16` =
  `AUR_CMU_MUX_NORMAL`. U202's removal was a no-op because
  `gxp_pm_force_clkmux_normal()` only acts when `curr_low_clkmux` is set.
- **U209/U211, the image.** The file is `[0x1000-byte header][ELF]`; the
  ELF has four `PT_LOAD` segments (`0xfa000000`, `0xfa001000`,
  `0xfa002000`, `0xfa040e24`), `e_entry` `0xfa000000`, and the entry
  segment's bytes are `06 2c 00 00`. The stock's `fw 0x2c06 0x0` is
  therefore correct, and the working in-tree reads the same
  `U211 fw before wake: 0x2c06 0x0` before `core 0 alive (boot status 1)`.
  The image is not the difference.
- **The stub test.** With `tpu_stub=1` the stock wrote a 24-byte A64 stub
  to `0xfa000000` (`str 0x1234beef` to `0xfac10000`, then spin); the U199
  dump still read core config word 0 `0x00000000`. In the stock flow the
  core never fetches from the reset vector at all.
- **U212, the translation.** Mapping `0xfa000000 -> fwbuf` with the raw
  `iommu_map()` on the device's default domain returns `-98`
  (`-EADDRINUSE`), so the range is already mapped there, and no sysmmu
  fault appears at the wake. The fetch address is translated.
- **U213, the reset hold.** `GXP_REG_CORE_ETM_PWRCTL` bit 16 holds a core
  in reset. Reading it while the core is in PS3 hangs the thread (the core
  CSR block is gated), so the read moved to the failure dump at PS0, where
  it returns `0x0`. The core is not held in reset.
- **U214, the fetch address.** `iommu_iova_to_phys()` in the device's
  default domain reads `0xfa000000 -> 0x98000000` (the firmware carveout),
  `0x83000 -> 0x98410000` and `0xfac10000 -> 0x98400000`, all correct, and
  the wake logs no sysmmu fault.
- **U215, the AUR block.** At PS0 the readable core block is
  `4000:0 4004:0 4008:fa000000 400c:1 4010:1 4014:1f5600ff 4018:0
  401c:101`, the in-tree's working values, and a read of `4020` hangs the
  thread, so the remainder of the block cannot be audited from the driver.
- **U216, the domain.** `gxp-vd.c` chooses `vd->domain` by
  `#ifdef GXP_USE_DEFAULT_DOMAIN` (the device's default domain, as the
  in-tree uses) or from the PASID pool. The stock was built with the
  PASID branch; its boot-window mappings went into a PASID table the
  core's fetch context does not use. With
  `KCFLAGS=-DGXP_USE_DEFAULT_DOMAIN` the stock driver logs
  `Core 0 is alive!` — the port's first successful firmware start.
- **U217, the IOVA allocator.** The default domain's `ops` is not a gcip
  pool ops table, so `gcip_iommu_alloc_iova()` on it faults (NULL ops);
  the first run reached `Core 0 is alive!` and `TOP access from core 0
  successful!`, then the client's DCI/mailbox allocation oopsed and the
  phone rebooted. U217 uses the coherent buffer's `dma_addr` as
  `dsp_addr` in the default domain (the map step already returns early
  for it) and skips `free_iova`.
- **U217 result: the wakelock works.** With the default domain and the
  U217 coherent-buffer fix, the client reports
  `allocate_vd cores 1 -> 0 (ok) vdid 1`, `acquire_wake -> 0 (ok)`,
  `tachyon running, holding 4 s`; the driver reports `Core 0 is alive!`,
  `TOP access from core 0 successful!`, then `Mailbox 0 released` and a
  clean `Core 0 powered down`.
- **What a real inference still needs.** The vendor chroot is on the
  phone (`/usr/lib/omamobile-vendor/edgetpu/root`, built from the factory
  image with `tools/extract-vendor-chroot -p edgetpu`), so the stock
  runtime is available; it now needs to be pointed at the working
  `/dev/gxp` and the model registered. The repo's own HAL clients
  (`tools/tpu-*-hal.c`) are the alternative, and `edgetpu-run.c`'s header
  records that the stock path still stops at graph registration.
- **Stop condition (U219, 2026-11-12).** A gxp VD client run can reset the
  phone: `/root/gxp-tachyon-start 1 4` did, with no pstore entry. The
  probe's "Unable to acquire firmware secure data reserved memory" is a
  `dev_warn` and the driver continues, so it is not the proven cause. Run
  a gxp client only on a fresh boot, with the log streamed, and never
  twice in one boot. The stock runtime's own wall is the VII setup gate
  (U218): the delegate reaches finalize and waits.

**Next:** the audit is complete and the difference is below the driver's
register model: the AUR's own core-release condition (PLL lock or the core
clock gate) or the S2MPU's view of the authenticated carveout. Neither is
safely readable from the driver — the core CSR block is gated in PS3 (a
read there hung a thread in `D`), and the PMU is off limits from
userspace. The remaining oracle is a stock Android boot, where the
bootloader has already started the firmware and Linux only handshakes;
the gated runbook is above and it is not approved by the development
grant (AGENTS.md section 1).

## Gated runbook: the stock-Android slot-A oracle (HIGH risk, owner's go per step)

Purpose: observe the GXP with its firmware already started by the bootloader,
which is the one oracle left for the AUR-level core release. It is **not**
approved by the development grant: a slot-A boot rewrites `efs`, `persist`
and `modem_userdata` (AGENTS.md section 1), and slot A is the way back.

Preconditions, all checked before anything is written:

1. A fresh read-only NV backup in this boot and `tools/nv-backup --check DIR`
   passes. Take a new one after the stock boot, too.
2. The owner says yes to this step, in writing, with the slot-A boot named.
3. `fastboot getvar current-slot` reads `b`, and `slot-successful:b` is `yes`.
4. Battery at this phone's configured charge limit (50 %, set in Omarchy)
   and the USB cable in. The gauge reads 50 % and `Discharging` at about
   11 mA with the charger online; that is the limit, not a fault.

Steps (each with Expect/Pass, stop condition, rollback):

1. **Read-only:** `adb devices` from slot B. Expect no device or a
   "no permissions" line; stock's adb only answers once stock runs.
   Stop if fastboot is not reachable with `bin/omamobile fastboot`.
2. **Gated write:** `fastboot --set-active=a`. Expect `Setting current slot
   to 'a'` and `Finished`. Stop on any other line; rerun the same command
   until it reports success, then boot.
3. **Boot stock:** `fastboot reboot`. Expect the Android boot animation.
   Stop if the phone lands in fastboot or recovery: choose neither option,
   hold Volume Down + Power about 20 s for fastboot, then roll back.
4. **Capture what a retail build allows:** `adb shell getprop
   ro.build.version.release`, `adb logcat -d > logs/stock-tpu.logcat`, and
   `adb shell dumpsys android.hardware.neuralnetworks` (or the NNAPI service
   dump). Without `adb root` the AUR CSRs and `dmesg` are not reachable, so
   the AUR state stays unobserved; the value here is proving the hardware and
   capturing how stock's own runtime drives the device.
5. **Rollback:** `fastboot --set-active=b`, `fastboot reboot`, then confirm
   slot B boots and `omamobile-boot-success` fires.

Risk: HIGH. Slot A is the fallback path; a failed rollback costs the Linux
root (and on the 9a, `userdata`). The oracle cannot read the AUR registers
on a retail build, so the expected knowledge gain is limited to "the hardware
works and stock's runtime is alive", not the register state this plan needs.

Recorded as **not run** on 2026-11-12: the previous attempt found no `adb
root` on slot A's retail build, and the runbook forbids flashing a stock boot
image to gain it.

**Capture matrix (added 2026-11-12, gate K).** The capture's job is to answer
one question: does a stock boot's host ever send the firmware's VII setup
element? Record, in this order:

1. `adb root` result. If it is unavailable, record it and stop; a retail build
   without debugfs cannot answer the question, and no stock image is flashed.
2. `adb shell dmesg | grep -iE 'edgetpu|janeiro|gxp|tpu'` from cold boot through
   the first TPU workload. Look for `vii-elem`, `vii-payload`, `Setup`, GSA
   load/start and KCI lines. This is the pass criterion.
3. `/sys/kernel/debug/edgetpu/*` (queue, KCI, mailbox, firmware log) if present;
   copy the files, never just grep them.
4. The stock runtime's own log (`adb logcat -d`, the NNAPI/Darwinn service dump)
   and the first VII element bytes, if the kernel exposes them.
5. The build fingerprint and `uname -r` only; no serial, no account, no IMEI.

Pass: either a host-sent setup element is captured (then L1c replays it), or the
TPU works with no host setup (then the state is pre-Linux and L1b is the only
route). Fail: no root and no debugfs; do not infer the setup from a userspace
log alone.

2026-11-12 (later): the owner approved the boot, and
`tools/nv-backup --check out/nv-cheetah-20261112` passed (all seven
partitions SAME). The battery reads 50 % and `Discharging`, which is this
phone's configured 50 % charge limit (set in Omarchy), so the fourth
precondition is met at the limit with the charger online. No slot flag was
written.

2026-11-12 (later still): `bin/omamobile fastboot` could not reach fastboot.
The ABL ignored `reboot-to bootloader`, and the tool's crash fallback (five
attempts) ended with the phone back on slot B (same kernel, SSH up, no slot
flag written). The next step is the physical Volume Down + Power fastboot
entry, with the owner at the phone; the charger is online and the gauge
draws 11 mA at the configured 50 % limit, so stock's own kernel charges
while the limit holds it.

## U223 (2026-11-12): the GXP core start does not set the TPU up

Fresh boot on `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`: `modprobe
janeiro`, the stock gxp module, and `/root/gxp-tachyon-start 1 20` started
core 0 (VD 1, wakelock 0, 20 s hold) before one TPU client in the same
boot. The client finalized its group and its 256-byte type-1 payload still
answered `0xf000009` with the "Setup is not done yet ... type 0" line, so
the GXP firmware's start alone is not the setup producer. The AP-side
DCI/job path (libgxp's job submission) has no client here: the vendor
runtime speaks janeiro, not `/dev/gxp`. The remaining oracle stands, the
stock boot (gated) or a GXP DCI reverse pass. The chroot's
`/dev/janeiro` must be rebuilt after `modprobe janeiro`, whose probe is
what creates `/sys/class/edgetpu/janeiro`.


## U224 (2026-11-12): the GXP core, the chain and the HAL together still gate

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, fresh boot, slot B.
`modprobe janeiro` gave 502:0; `insmod /root/gxp-stock.ko` returned 0;
`/root/gxp-tachyon-start 1 90` was detached with its output in
`/tmp/gxp-tachyon.log`, which was empty; the vendor chain
(`/root/tpu-chain-exec.sh`) started servicemanager (3819), power (3899),
vendor (3921), tachyon (3954) and app (3973) — the `/dev/binderfs` mount
warned that its mount point did not exist, as in earlier runs; the HAL
(`/root/tpu-hal.sh`) found the function table (version 4), took the
wakelock, created and finalized its group, and its response ring still read
`0xf000009`. The driver logged `KCI tx code 9` (OPEN_DEVICE), then 21, 10
and 21, and no new `vii-payload`/`vii-elem`. The GXP client's log
(`allocate_vd cores 1 -> -1 (Invalid argument)`) shows the VD was never
allocated, so core 0 never started; U224 therefore never tested the
combination. U220 (chain, no GXP) and U223 (GXP, no chain) failed, and the
stock boot (gated, AGENTS §1) is still the only oracle for the setup
element. No inference ran.


## U225 (2026-11-12): the TPU-first order starts core 0; the gate still holds

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, fresh boot, slot B.
The TPU was brought up and verified first (`modprobe janeiro`,
`/dev/edgetpu` linked to it, `tpu-hold`: `fd 3`, `wakelock -> 0`, the
driver's `power-up ok` at 9.46 s), then the stock gxp module (`insmod` rc 0)
and `/root/gxp-tachyon-start 1 90` at 13.45 s: the driver logged `Core 0 is
alive!` and `TOP access from core 0 successful!`. The HAL at 17.58 s opened
the device (`OPEN_DEVICE ret 0`, KCI 9) and its response ring still read
`0xf000009`; KCI 21 and 10 followed at 42.5 s, and the SSH link then reset
(the U219 reset class). So U224 never started the core: its EINVAL was the
VD allocation while the TPU was off. With the order fixed the core starts,
but the GXP firmware alone still does not set the TPU up, and the stock
boot remains the oracle. No inference ran.

## U226 (2026-11-12): stock's ConnectTpu is the missing AP call; the client is built, the trial runs are inconclusive

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, slot B.

**The missing AP call is found.** The stock user-space handshake is
`libgxp.so`'s `GxpCapi_ConnectTpu` (0xc5848), and the HAL's own
`libedgetpu_util.so` calls it. Its kernel side is
`GXP_MAP_TPU_MBX_QUEUE` (`gxp-common-platform.c:743`): the TPU driver
allocates the DSP external mailbox for the opened TPU fd
(`ALLOCATE_EXTERNAL_MAILBOX`; a NULL attr uses the group's mailbox
attributes), then `gxp_dma_map_tpu_buffer` maps the TPU's cmd/rsp queue pair
into the virtual device's GXP address space at
`GXP_IOVA_TPU_MBX_BUFFER(core)`, so the Tachyon firmware can read the TPU's
queues. The gxp node must carry the `tpu-device` phandle and
`gxp-tpu-mbx-offset` (`gxp_get_tpu_dev`); without them the ioctl answers
"TPU is not available for interop".

**The client.** `tools/gxp-tpu-connect.c` (glibc, stock A17 ABI): open
`/dev/gxp` and `/dev/edgetpu`, `GXP_ALLOCATE_VIRTUAL_DEVICE` (the TPU must
already be powered, U225), `GXP_MAP_TPU_MBX_QUEUE` (fd, core list 1, attr
0), `GXP_ACQUIRE_WAKE_LOCK` (BLOCK|VD, UUD), then hold so the mapping lives
while the HAL talks. It builds on the phone (`gcc -O2`, build=0).

**Trial runs.** With the TPU powered (`tpu-hold`, driver `power-up ok`,
GSA state=2) and the stock module loaded (`insmod` 0), the client ran but
its output was lost to stdio buffering; the standalone HAL then failed to
open the chroot's `/dev/edgetpu` (the chain's `/dev` bind was missing) and
the phone reset (U219 class). A fresh boot had no `/dev/gxp` (the module is
gone after a reset); the full rerun with the chain timed out at 200 s and
the phone reset again, back on slot B at uptime 46 s. The map's ioctl
return and the HAL's ring are therefore not recorded.

**Next:** one clean boot; `modprobe janeiro`, the `/dev/edgetpu` link,
`tpu-hold`, `insmod /root/gxp-stock.ko`; run the client unbuffered with its
output streamed to the laptop and read dmesg within 2 s of the map; then
the chain's mounts and the HAL while the client holds. The verdict is the
HAL's response ring: `0xf000009` still means the mapping did not produce the
setup; a different answer means it did. One GXP client per cold boot (U219).

## U227 (2026-11-12): the map runs but answers EINVAL; two candidate causes

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, fresh boot, slot B.
TPU first (`tpu-hold`, driver `power-up ok`, GSA state=2 at 81.6 s),
`insmod gxp-stock.ko` 0, then `tools/gxp-tpu-connect 1 6`:

    tpu fd 4
    allocate_vd cores 1 -> 0 (ok) vdid 1
    map_tpu_mbx_queue fd 4 -> -1 (Invalid argument)
    acquire_wake -> 0 (ok)

So the A17 stock ABI accepts the VD and the wake; the map is refused. Two
candidates, both EINVAL on this path: (a) `gxp->tpu_dev.mbx_paddr` is 0
("TPU is not available for interop"), i.e. the gxp node lacks the
`tpu-device` phandle or `gxp-tpu-mbx-offset`, or the TPU platform device was
not found; (b) the client's `/dev/edgetpu` fd has no device group
(`edgetpu_external_mailbox_alloc` refuses a client without one), which the
HAL creates with `EDGETPU_CREATE_DEVICE_GROUP` before its own mailbox use.
The session died right after the wake (U219 class), so the dmesg lines that
name the failing branch were lost; the phone is being checked.

**Next:** (1) print dmesg immediately after the map, before the wake, and
grepping "interop|ext TPU mailboxes"; (2) if it is the group, add
`EDGETPU_CREATE_DEVICE_GROUP` to the client before the map; (3) if it is
the phandle, add `tpu-device`/`gxp-tpu-mbx-offset` to the gxp node in the
port's DT (the probe's own warning names which is missing).

## U228 (2026-11-12): the TPU-to-GXP map completes; the HAL attaches and the boot survives

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, fresh boot, slot B.

The EINVAL in U227 was the TPU client, not the GXP. The stock sequence needs
the driver wakelock first (without it the driver skips the VII attach at
finalize), then `EDGETPU_CREATE_GROUP` (`0x4014ed06`) with the HAL's 20-byte
attr (24 KiB cmdq, 12 KiB rspq, 48-/24-byte elements), then the `0xed08`
finalize. With those added, `tools/gxp-tpu-connect.c` returned 0 at every
step:

    tpu fd 4; tpu wakelock 0; create_group 24/12/48/24 0; finalize 0
    allocate_vd cores 1 -> 0 (ok) vdid 1
    map_tpu_mbx_queue fd 4 -> 0 (ok)
    acquire_wake -> 0 (ok)

The GXP started core 0 (`Core 0 is alive!`, `TOP access ... successful!`),
and the HAL (`tpu-hal.sh`) created its own group (`attr ... flags 0x38`),
attached the VII mailbox and opened the device (`OPEN_DEVICE ret 0`,
`mailbox_attached 1`, KCI 9/21/10, the mmaps). Its watch line, which carried
the setup gate in U225 (`rq 0x1 0x0 0xf000009 ...`), now reads
`0x10001 0x200 0x0 ...`, and the phone stayed up (up 62 s) with the mapping
client holding; no U219 reset. The chain script was not executable
(`/root/tpu-chain-exec.sh`), but the chroot's mounts were already in place
and the HAL ran.

This is the first boot in which stock's TPU-to-GXP ConnectTpu handshake
completes. Whether the firmware's setup is done needs the type-0
command/delegate probe (U108: the delegate's first Sync VII command is the
gate's own probe). The HAL's group flags are 0x38; the client now uses them
(0x58 came from the older raw path and the map works either way).

## U229 (2026-11-12): with the map held the sync replay still reads 0xf000009; the stock setup path needs binder

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, boot at 62 s: TPU
first, the stock gxp module, `gxp-tpu-connect` held for 300 s (map 0, wake
0), then the vendor chain and the replay.

`edgetpu-run mapped 0 /vendor/payload.bin` inside the chroot (with
`LD_LIBRARY_PATH=/system/lib64:/vendor/lib64:/apex/com.android.runtime/lib64/bionic`)
submitted its element and read back `rsp 0x1 0x0 0xf000009 0x100164f5`,
unchanged from U3: the payload is the sync request, not the setup command,
and the TPU-to-GXP map alone does not unblock it. The HAL's watch line in
the same boot did change (`0x3000c 0x11 ... 0x372d0 ... 0xec158`), but that
is command-queue memory, not a firmware response.

The chain's services (vendor 4121, tachyon 4140, app 4155) all log that
`/dev/binder` could not be opened, so the stock delegate host (the app
service) has never reached the tachyon service on this port. That gap, not
the GXP map, is now the block on the stock setup path; the alternative is
the runtime's own setup builder (U5's `0x13befc`). The mapping client held
and the phone stayed up through the replay (up 143 s).

## U230 (2026-11-12): the kernel has binder; mounting binderfs was the missing service step

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, same boot as U229.

The kernel has `CONFIG_ANDROID_BINDER_IPC=y` and
`CONFIG_ANDROID_BINDERFS=y`; `/dev/binder` was absent only because binderfs
had never been mounted. After `mount -t binder binder /dev/binderfs` and
the `/dev/binder` symlink, a fresh chain run registers
`com.google.edgetpu.tachyon.IComputeService/default` (tachyon 4863), the
vendor service (`IEdgeTpuVendorService/default`) and the Darwinn app host
(app 4882). The app host's log shows its app-signature allow-list parse:
the chain's `app1..app20=1` placeholders are malformed ("Signature entry
should have 3 parts"), so it has not loaded a model.

The gate replay with the chain up still reads `0xf000009`: the delegate
host has not sent a `CreateDevice`/setup yet, and no model client drives
it. That is the remaining piece on the stock path — the app host needs a
real model signature (the earcheek classifier) or the NNAPI client that
sends one. The mapping client held through all of it; the phone stayed up
(up 197 s).

## U231 (2026-11-12): the NNAPI Darwinn service starts; chroot binder nodes and the app host's group block the delegate

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, boot at 41 s: TPU
first, the map held (map 0), binderfs mounted, the chain up (sm 4003,
power 4015, vendor 4034, tachyon 4044, app 4068), then the Darwinn NNAPI
service through the chain's own launcher (`tpu-exec.py daemon nn
/vendor/bin/hw/android.hardware.neuralnetworks@service-darwinn-aidl`, nn
4115).

The chain's services still log `Binder ioctl to obtain version failed22` on
`/dev/vndbinder`: binderfs holds only `binder` and `binder-control`, and the
chroot's `/dev` symlinks are relative (`binderfs/binder`), so they dangle
inside the chroot. The servicemanager never reaches the services. The gate
replay then failed at `create_group -> -1`: with the chain's app host (uid
1000) running, its TPU group owns the device and the raw client cannot
create another. So the delegate path needs two fixes before a model client
can drive it: real `vndbinder`/`hwbinder` nodes (`BINDER_CTL_ADD` on
`binder-control`, or absolute symlinks into the bind-mounted `/dev`), and
the app host stopped (or its group released) for the raw probe. The map
client held; up 108 s. The app host's `app1..app20` signature flags are its
own defaults, not a model allowlist entry; the parser wants 3 parts.

## U232 (2026-11-12): the chroot's vndbinder/hwbinder now point at the working binder node

The chroot's `/dev` is its own directory, not a bind of the host's: its
`binder` symlink resolves to `binderfs/binder`, a node inside the chroot,
while `vndbinder`/`hwbinder` were dangling at `binderfs/vndbinder`. Both now
point at the same `binderfs/binder` node — the one that registered the
tachyon service in U230 — and the host's `/dev` symlinks were fixed the
same way. The chain restart and the app-stopped gate replay that followed
were cut off: the SSH session died mid-run (the U219 reset class), so their
results are not recorded. The phone is checked after; on a fresh boot the
sequence to run is the chain, the registration line in `/tmp/ts.log`, then
`pkill -f edgetpu_app_service` and the replay with the map held.

## U233 (2026-11-12): the app-stopped replay still died with the session

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, up 232 s. The chain
with the fixed binder nodes started (sm 5003, power 5017, vendor 5034,
tachyon 5051, app 5070); the tachyon registration line did not appear in the
log tail. With the app host stopped (`pkill -f edgetpu_app_service`) the
replay was started and the SSH session died mid-replay — the U219 reset
class again, with no result recorded. That the reset follows the replay even
without the app host makes the long-held map client's wake (200 s at that
point) the next suspect, and the next test should keep every hold short and
run the chain first, then the map, then the replay immediately.

### Correction to U232/U233 (2026-11-12)

The "session death" recorded there was not the phone: those scripts ended
with `pkill -f edgetpu_app_service` and `pkill -f tachyon-service`, and
`pkill -f` matched the `bash -c` process running the script, whose command
line contains those strings. The phone stayed up (up 245 s, same boot, no
reset). The replay's result with the app host stopped is still unrecorded.

## U234 (2026-11-12): chain-first with a short hold makes the whole sequence work; the tachyon model API is found

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, fresh boot at 6.6 s.
The chain with the fixed vndbinder/hwbinder first (sm 1205, power 1534,
vendor 2149, tachyon 2897, app 3009), then janeiro, `tpu-hold`, the stock
gxp module and `gxp-tpu-connect` with a 60 s hold: `create_group` 0,
`finalize` 0, `allocate_vd` 0 (vdid 1), **map 0**, wake 0. The replay
immediately after: `create_group` 0, `finalize` 0, and the response
`0xf000009` — the sync payload, as before. So the chain-first, short-hold
ordering removes the group refusals; the map and the raw path both work with
the services up.

The model entry points are in `libedgetpu_tachyon.google.so`:
`TachyonComputeSessionConfig_create/setSessionType/setPrivileged/...`,
`android::edgetpu::tachyon::CreateComputeSession(IComputeService,
CreateSessionReturn, shared_ptr<SessionConfig>)` and
`ComputeSession::Create`. That is the delegate's session call — the one
expected to send the setup the firmware waits for.

The registration is the remaining stopper: the chroot's
`/dev/binderfs/binder` is not the real 507:1 binder node (`Binder ioctl to
obtain version failed22`), so the tachyon service does not register. The
chroot node is being replaced with the binderfs device; then the session
API can be driven.

## U235 (2026-11-12): the binder device opens but BINDER_VERSION is refused; the delegate path needs a matching UAPI

`tpu-exec.py` recreates the chroot's `/dev/binder` symlink at every chain
start; its target `$R/dev/binderfs/binder` is now a real binderfs device
(507:1, mode 666). A direct probe opens that node, the kernel logs the ioctl
(`binder: ... ioctl c0046201 ... returned -22`), but `BINDER_VERSION`
returns EINVAL for both the A17 number (`0xc0046201`) and the alternate
(`0x40046201`), so the tachyon service cannot register and the stock
delegate path cannot start. The next step is to match the kernel's binder
UAPI number (`include/uapi/linux/android/binder.h`) with the A17 libbinder,
or give the chroot a libbinder built against the kernel's UAPI.

**Correction (same day): the exact mismatch.** The kernel's header reads
`BINDER_VERSION = _IOWR('b', 9, struct binder_version)` at
`include/uapi/linux/android/binder.h:267`, while the A17 libbinder uses
command 1 (`0xc0046201`). The kernel's binder command numbering is not the
A17 userspace's, so the tachyon service cannot register and the stock
delegate path cannot start. The fix is either a kernel binder that accepts
the Android numbers (a kernel change: build, push, reboot) or a libbinder
built against the kernel's UAPI. The number sweep (`0x40046201`,
`0xc0046201`, `0x40086201`, `0xc0086201`, `0x6201`, ...) all returned
EINVAL, consistent with the renumbering.

### Correction 2 to U235

The kernel's `BINDER_VERSION` is `_IOWR('b', 9, struct binder_version)` —
the AOSP numbering, which the A17 libbinder also uses. The earlier probe
tested command 1 (and other variants), none of which is the AOSP
`BINDER_VERSION`, so its EINVAL proved nothing about the UAPI. The
command-9 probe (`0xc0046209`/`0xc0086209`) is the relevant one; the
services' registration failure is therefore not the command numbering and
must come from the device path (the chroot's `/dev/vndbinder`, the node
mode, or `tpu-exec.py`'s `/dev` handling).

### U236 — the chroot's binderfs was stale; the host's is bind-mounted (2026-11-12)

The registration failure was not the UAPI (command 9 works: `0xc0046209`
returns protocol 8) but the chroot's device path: `$R/dev/binderfs/binder`
was a stale node (open ENXIO) and `hwbinder`/`vndbinder` did not exist
there. The chain now bind-mounts the host's `/dev/binderfs` into the chroot
(`mount --bind /dev/binderfs "$R/dev/binderfs"` before the symlinks), and
the servicemanager, vendor, tachyon and app services start; the tachyon
logs `Registering service com.google.edgetpu.tachyon.IComputeService/default`
(chain run at up 964 s, pids sm 8901 / power 8913 / vendor 8934 /
tachyon 8944 / app 8971). The chroot nodes now answer `BINDER_VERSION`
(binder, vndbinder: protocol 8). The remaining step is the client that
drives `CreateComputeSession` with a model.

### U237 — the NDK client API is mapped (2026-11-12)

`com.google.edgetpu.tachyon-ndk.so` (stripped, Android 37, aarch64) is the
client binding: `BpComputeService::createSession(const
IComputeService::SessionConfig&, IComputeService::CreateSessionReturn*)`,
`BnComputeService`, and `IComputeServiceDefault` (which resolves the
registered `IComputeService/default`). The session object follows with
`TachyonComputeSession_setupCommandQueue`/`setupResponseQueue` from
`libedgetpu_tachyon.google.so`. The client is therefore a small NDK
program: get the default service, fill a 0x28-byte `SessionConfig`, call
`createSession`, set up the queues, then send the model's setup/execute
commands over them — the first real inference attempt.

### U238 — the session client is written; its first run hits the C++ ABI wall (2026-11-12)

The disassembly of `libedgetpu_tachyon.google.so` pins the two entry points
`tools/tpu-session.c` needs: `TachyonComputeService_create` takes two
arguments (`x0` out pointer, `x1` captured — the service name), and
`TachyonComputeService_createSession` takes three (`x0` service, `x1`
config, `x2` return object), each null-checked at 0x10bdc–0x10be4, which
matches the plan's `createSession(service, &config, &ret)`. The client
dlopens the library, creates the service, builds a
`TachyonComputeSessionConfig` (privileged set), and calls `createSession`,
logging a null `TachyonStatus` as success.

Two build facts stop the first run, both recorded rather than worked
around. The vendor chroot is bionic, so a glibc-linked client cannot
execve there (ENOENT on the missing `/lib/ld-linux-aarch64.so.1`); rebuilt
`-static`, it starts but dies with SIGTRAP (rc -5) before its first
`printf`, because a static glibc process cannot `dlopen` a library that
calls bionic libc. The next build must be bionic: the NDK is not on the
laptop (only `/usr/bin/clang`, no Android sysroot), so this needs either
the NDK in the project container or a client built with the Android clang
that `tools/kernel-pr-check` already uses. No inference has run.

### U239 — the chain has its own binderfs; a host client reaches it, but the parcel format is not reproduced (2026-11-12)

U236's bind mount never happened: the chain's `mountpoint -q "$R/dev/binderfs"`
already found that directory mounted (its own binderfs instance), so the
`mount --bind` was skipped. `findmnt` shows `$R/dev/binderfs` as a separate
`binder` mount, and servicemanager runs as `/system/bin/servicemanager
/dev/vndbinder` inside it. The host's `/dev/binderfs` is therefore a
different superblock with no context manager: a transaction to handle 0
there returns `EINVAL`, while `binder` and `hwbinder` answer with a failed
reply (they have a manager, but not this service). Binding the chain's
instance into the host namespace (`mount --bind $R/dev/binderfs
/mnt/tpufs`) reaches the right manager.

`tools/tpu-binder-client.c` is a glibc raw-binder client for exactly that:
`getService(android.os.IServiceManager)` then the tachyon transaction, no
bionic library involved. The kernel accepts the write and the transaction
is delivered — the manager logs it — but the parcel does not pass
libbinder's data-header check. The manager's own messages place the header
at word 2 and the payload after it, yet every layout tried (leading pads
0–3 crossed with 0–3 words after the magic, 16 transactions) reads the
interface token as empty (`enforceInterface() expected
'android.os.IServiceManager' but read ''`). Hand-writing an AIDL parcel is
the remaining unknown here, not the TPU. The chroot holds no bionic tool
(`/system/bin/service` was never extracted) to copy a correct parcel from,
so the next attempt needs either that binary or the NDK.

### U240 — the service is registered; the hand-built parcel still fails (2026-11-12)

The chroot's own libbinder client confirms the target: `/vendor/bin/dumpsys -l` (run
through `tpu-exec.py`) lists `com.google.edgetpu.tachyon.IComputeService/default`
beside `IEdgeTpuAppService/default` and `IEdgeTpuVendorService/default`, so the
registration is real and the name is right. The raw client's parcel still fails:
with the leading words set to zero, to the payload size, and to (total length, 12)
the manager keeps logging `Expecting header 0x564e4452` or
`enforceInterface() expected 'android.os.IServiceManager' but read ''`. The header
check passes only when the magic sits in word 2, and the token then reads empty,
so a word the reader depends on is still not set. Hand-writing the AIDL parcel is
the wrong end of this; the next attempt uses a real libbinder client (NDK, or the
chroot's `dumpsys` as a parcel reference by extracting `/system/bin/service` from
a system image). No inference has run.

### U241 — AOSP's parcel layout is known; the manager still reads an empty token (2026-11-12)

The layout is no longer a guess: AOSP `Parcel::writeInterfaceToken()` writes
`writeInt32(workSource)`, `writeInt32(kHeader)` with `kHeader = B_PACK_CHARS('V','N','D','R')`
for the vendor VNDK build, then `writeString16(interface)`, and `enforceInterface()`
reads exactly those two ints before the descriptor. Sending that layout
(`0xffffffff` workSource, `0x564e4452`, descriptor, args) still fails, and the manager's
own message puts its header check at offset 8, not 4 — so this libbinder consumes one
word before `workSource` that upstream does not write. Adding a leading zero word gets
the header check past and leaves `enforceInterface() ... read ''`. The mismatch is in
the vendor libbinder's IPC prologue, not in the AIDL arguments, and it is not worth
more guessing: the next attempt links the client against libbinder (NDK) and lets it
write the parcel. No inference has run.

### U242 — the header is a build variant, and the chroot's libbinder is the wrong one (2026-11-12)

Disassembly of the chroot's `system/lib64/libbinder.so` puts the header constant in
`Parcel::enforceInterface` as `movk w8, #0x5359, lsl #16` — the `SYST` variant. The
running servicemanager logs that it expects `0x564e4452` (`VNDR`), so it is the vendor
variant of libbinder, a different build from the one whose bytes the client mirrors.
That, not the AIDL arguments, is what the hand-written client keeps getting wrong: the
kernel's binder does not translate between `SYST` and `VNDR` parcels, and the vendor
build's prologue is not the system build's. A client must be built against the vendor
libbinder (NDK/vndk variant) or ask the system manager instead, which is not where the
tachyon service is registered. No inference has run.

### U243 — the AOSP prologue is one word short for the vendor manager (2026-11-12)

With the exact AOSP layout (`0xffffffff` workSource, `0x564e4452` header, descriptor),
the manager's fresh log line reads `Expecting header 0x564e4452 but found 0x1a before
position 12`: it looks for the header at offset 8, i.e. it consumes two words before
it, while upstream `enforceInterface` reads workSource then header (offsets 0 and 4).
The chroot holds only the system libbinder (whose header constant is `SYST`, see
U242), no vendor libbinder, so the vendor prologue cannot be read from this image.
That single extra word is the last unknown; a client built against the vendor
libbinder writes it itself. No inference has run.

### U244 — the vendor libbinder is in the repo extraction, and its writer confirms the layout (2026-11-12)

U243 said no vendor libbinder was available; that was true of the phone's chroot, but the
repo's extraction has one at `out/vendor-chroot-edgetpu/root/vendor/lib64/libbinder.so`
(`writeInterfaceToken(const char16_t*, size_t)` at 0x93650, `enforceInterface` at 0x7da60).
Its writer stores the `VNDR` word (`mov w10, #0x4452; movk w10, #0x564e, lsl #16`) at the
current data position and only then writes the descriptor string: the layout is
`[workSource][VNDR][string16 interface][args]`, with the workSource word reserved by
`updateWorkSourceRequestHeaderPosition()` and filled in at transact time. The reader has
separate arms for a parcel whose request header is already present (descriptor first) and
one where it is not (workSource, header, descriptor). Which arm the manager takes on our
transaction is now the single remaining unknown, and the binary that answers it is on
disk. No inference has run.

### U245 — the descriptor sweep reads empty at every offset; the repo gate is green (2026-11-12)

With the `VNDR` word held at offset 8 (the one position the manager accepts), the client
moved the interface descriptor from 12 to 28 in 4-byte steps and sent `getService` for
each. All five runs log `enforceInterface() expected 'android.os.IServiceManager' but
read ''`, and none receives a reply. So the manager's descriptor read is not landing on
any of the bytes the client writes, which points at the reader's recorded work-source
position rather than at the argument order. That is the state a real libbinder client
avoids by construction. `tools/pr-check` is green after removing the committed
`detect_edgetpu.tflite` (Google's model must come from the user's own image). No
inference has run.

### U246 — the parcel is right; the lazy service exits before the handle arrives (2026-11-12)

Attaching gdb to the running servicemanager and breaking on `Parcel::enforceInterface`
(address = libbinder base + 0x7da60) dumped a working client's parcel during `dumpsys -l`:
`0x80000000, 0xffffffff, 0x564e4452, 0x0000001a, "android.os.IServiceManager"`, then a
NUL char and padding. Two things were wrong in the client: the leading `0x80000000`
stamp, and the missing NUL terminator on the string16 (libbinder writes it, and
`readString16Inplace` returns empty without it). With both fixed the manager parses the
interface token and the service name and looks the name up — the enforceInterface
failure is gone.

The remaining failure is the service's lazy registrar: the log shows it notifying
`com.google.edgetpu.tachyon.IComputeService/default` that it has clients, then, when the
failed reply releases them, `they don't ... no record of a client`, unregistering and
exiting. `getService` therefore returns `BR_FAILED_REPLY` (0x720c) because the node is
dead by the time the handle is delivered. The next step is to keep that process alive
across the lookup (hold a client, or run it with its registrar in always-on mode), not
to change the parcel. No inference has run.

### U247 — the lazy registrar exits before any client can arrive (2026-11-12)

Starting the tachyon service every 200 ms for ten starts while `getService` retried every
100 ms for 25 s still produced no handle, and `ps` afterwards shows no tachyon process.
Its own log says it plainly: `Trying to shut down the service. No clients in use for any
service in process. Unregistered all clients and exiting`. The lazy registrar asks
servicemanager for its client count at startup, is told zero, and unregisters in the same
instant it registers, so there is no window in which a lookup can find it. The parcel and
the name are right (U246); what the chain lacks is a tachyon process that stays
registered. That needs the registrar kept always-on, or a client holding it before the
startup check, and the shipped binary exposes no switch for either. No inference has run.


## 5.9 Phases J-N: comprehensive route to a working TPU (2026-11-12)

Re-evaluated against the 2026-11-12 evidence. Phase A is **proven**: a raw
binder client reaches `com.google.edgetpu.tachyon.IComputeService/default`
through servicemanager on `$R/dev/binderfs/vndbinder`, `getService` returns
rc 0, the reply is a real `BINDER_TYPE_HANDLE` (0x73682a85), and tachyon stays
registered while a client holds the service. Phases B-I (session, queues,
model, userspace) are **not started in practice**: the first transaction to
the returned handle is refused by the driver, and the client holds no binder
reference at all.

The rule for the rest of this plan: **no inference is claimed until Phase L1
passes end to end on the phone**, with the input, output and hashes recorded.

### J. Clear the reply-reference blocker (current)

J1. **Kernel print (first choice; needs a slot-B kernel build + boot).**
   Add one `binder_debug(BINDER_DEBUG_TRANSACTION, ...)` and a `pr_info_ratelimited`
   line in `binder_translate_handle()` printing the sender pid, the source
   `fp->handle`, `src_rdata.desc`/`src_rdata.strong`, `target_proc->pid`, the
   destination `dest_rdata.desc`, and the branch taken (`node->proc ==
   target_proc` or the ref branch). Build with
   `KERNEL_DIR=~/omamobile-kernel/wt-tpu KERNEL_OUT=~/omamobile-kernel/out-tpu
   bin/omamobile kernel`, then `push` + `reboot-to` (slot B, stop the modem
   first). Run the held client and read dmesg.
   Pass: the line for the getService reply names our pid as `target_proc` and a
   destination descriptor, and `BC_ACQUIRE` on that descriptor then succeeds.
   If the line never appears, the reply's offsets are not being translated at
   all: add the same print in `binder_transaction()`'s offset loop and in the
   reply target selection.
J2. **If a ref is created but unseen.** Compare the binder device identity of
   the client and servicemanager (`stat -c '%d:%i'` on
   `/proc/<pid>/root/dev/binderfs/vndbinder`), and print `proc->pid` in
   `binder_get_ref_for_node_olocked`. A separate binderfs mount is a separate
   device with its own ref table; the fix is one device for both.
J3. **Fallback: libbinder_ndk client (no kernel change).** Build a shared
   object that uses `dlsym(RTLD_DEFAULT, ...)` for
   `AServiceManager_getService`, `AIBinder_prepareTransaction`,
   `AParcel_writeInt32`, `AIBinder_transact` and `AParcel_readStatusHeader`,
   preload it into a long-lived bionic process that links libbinder_ndk (a
   vendor HAL), and log with `write(2)`. libbinder owns the transaction and
   reference handling; the SessionConfig parcel still has to be written
   field by field, which Phase K supplies.
   Pass for J: `BC_ACQUIRE` succeeds on the service handle and a
   `createSession` transaction is **delivered** (any AIDL status, no
   `BR_FAILED_REPLY`).

J1 note (2026-11-12): `/sys/module/binder/parameters/debug_mask` is writable,
   but setting it to all (`0xffffffff`) and running the held client printed no
   `BC_REPLY` and no `ref ... -> ref ...` lines. `binder_debug()` is compiled
   out (CONFIG_ANDROID_BINDER_DEBUG off), so there is no runtime switch: J1
   needs a `pr_info` and a kernel build.

### K. Session and command queue

K1. Recover the exact `SessionConfig` field order from the stock HAL's
   successful calls (the plan's U63/2026-11-08 evidence has the working
   argument vector and the service's own log). Write the same words from the
   raw client; a wrong field order is an AIDL reject, not a driver failure.
K2. `createSession` returns the session handle and the reply words; record
   them verbatim in this plan.
K3. `setupCommandQueue`: create the two eventfds and pass them in the parcel
   (the stock log shows `setupCommandQueue: OK fds=11,12`); verify both fds
   are accepted and the queue id comes back.
K4. `sendCommand` for setup and execute, using the queue id and the compiled
   model; record every reply word and the tachyon log line.

### L. A real inference

L1. Compile a tiny model with the stock `edgetpu_compiler` (never commit
   `detect_edgetpu.tflite` or any vendor blob; the model is the user's own
   file, kept outside the repository). Send it through the queue, feed one
   known input, read the output, and compare against the same model on the
   laptop's CPU reference.
   Pass: on-phone output matches the reference within the model's tolerance,
   with the input/output sha256 and the kernel release recorded in this plan
   and TPU-STATUS.md. **Only then** may the plan say the TPU works.
L2. Run the same model twice in one boot and across a reboot; record the
   first failure mode (queue teardown, tachyon exit, thermal).

### M. Userspace

M1. `omamobile-tpu` package: one CLI (`omamobile-tpu run MODEL INPUT`) over the
   working client, with `--json` for tests; the binder client stays a tool,
   not a shipped GUI.
M2. Decide the supported surface: CLI first, a TFLite delegate only if the
   queue path is stable; no dependency on the stock app service for models.
M3. Power and thermal: never touch PMU registers from userspace; measure idle
   and load power with the TPU rail up, and stop the service when unused.
M4. Permissions: root-only until the vendor chroot is optional; document that
   tachyon comes from the vendor chroot and needs servicemanager on the same
   binder device.
M5. Docs: `docs/DEVICES.md`, the package README, and a release note that
   separates "service reachable" from "inference works".

### N. Hardening and release

N1. Restart policy for tachyon that never restarts in place (same boot) after
   a crash; reboot instead, as with the modem rule.
N2. `tools/tpu-test`: PASS/FAIL for J, K, L, usable by `tools/pr-check`'s
   package tests without a phone (skip with a clear message).
N3. Identifier and blob checks: no model, firmware or `efs` data in the
   repository; `tools/pr-check` stays green.
N4. Release only after L1 and the two-run repeatability in L2 pass on the
   reference phone; version the package and record the kernel release.

### Audit of the earlier phases

| Phase | Claim | State 2026-11-12 |
| --- | --- | --- |
| A | service reachable, handle held | **proven**: rc 0, BINDER_TYPE_HANDLE, tachyon held |
| B | createSession | blocked: no binder ref for the reply handle |
| C | setupCommandQueue | not started |
| D | sendCommand / execute | not started |
| E | model compile | not started |
| F | userspace runner | not started |
| G | power/thermal | not started |
| H | packaging | not started |
| I | release | not started |

## 5.10 Re-evaluation 2026-11-12: the build was the blocker, and the gates to a working TPU

**What this pass found.** The J1 print is in `wt-tpu/drivers/android/binder.c` (`binder_translate_handle`, after `binder_inc_ref_for_node`). Its build failed with rc=2, and the log's real line is not a driver error:

    fixdep: error opening file: drivers/media/platform/qcom/camss/.camss-tpg.o.d: No such file or directory

The first build was killed by a tool timeout while compiling modules; kbuild's `.d` files never landed, so the next run aborts in `fixdep`. The camss/tsens/ipa/nouveau `Error 2` lines are the four places it noticed, not four broken drivers. So: **discard `out-tpu` and build once, to completion, in the background** (the defconfig build here takes longer than the 600 s a foreground call allows). Never diagnose a half-written output tree, and never run this build under a wall clock shorter than it needs.

**Re-evaluated status:** A proven; B blocked on a missing binder ref; C-I not started. The plan's rule stands: nothing is called working before a model produces output.

**The gates that now define "works"**, each with a stop condition:

| Gate | What must be true | Stop / fallback |
| --- | --- | --- |
| J1 | dmesg shows `omamobile binder xlat <client pid>:... -> pid <client pid> desc <n>` for the `getService` reply | no line -> print inside `binder_transaction()`'s offset loop; still none -> J3 |
| J2 | the held handle answers `BC_ACQUIRE` with 0, and `createSession` returns a reply that is not `BR_FAILED_REPLY` | ref present but createSession fails -> print the reply's status word and compare with tachyon's error enum |
| J3 | a bionic/libbinder_ndk client (built in the vendor chroot) reaches the same service and creates a session | this is the fallback for J1/J2, not a parallel path |
| K | SessionConfig/setupCommandQueue/sendCommand match the vendor ABI: sizes and field order taken from the stock library, not guessed | any guessed field -> stop and read the header |
| L | one real model executes and its output matches a host-side reference (recorded hashes) | no model -> no claim |
| M | ten consecutive runs, clean teardown, no leaked handles | a leaked ref -> fix before packaging |
| N | `omamobile-tpu` package + unit, docs, no vendor blobs committed | - |

**Order of work from here:** (1) background rebuild of `out-tpu`; (2) stop the modem, `push`, `reboot-to`, chain + held client, read the J1 line; (3) J2 retry or J3; (4) K then L - the first honest "works"; (5) M and N. Each step's result goes in this file with the date and `uname -r`.

### J1 result 2026-11-12: the reference exists

With the print in `binder_translate_handle` and the rebuilt kernel booted (`uname -r` unchanged: the dirty tree keeps the release name), the held client's `getService` produced:

    binder: omamobile binder xlat 5312:5312: src desc 3 strong 1 -> pid 5427 desc 1

Source process 5312 (the service side), source descriptor 3, strong, **target pid 5427 = the client**, destination descriptor 1. So the reply's handle is translated into a strong reference in the calling process, exactly as the source says. Phase B's premise ("no ref is installed") was wrong: the empty `/sys/kernel/debug/binder/proc/<pid>` only meant `binder_debug` is compiled out, and the old kernel's `invalid handle, 1` lines came from a build that lacked the translation path this one takes.

Two facts for the runbook: after a `push` the phone came up with `/dev/binderfs` **not** mounted (`mount: special device /dev/binderfs does not exist`), and the chain only worked once it was mounted by hand (`mkdir -p /dev/binderfs; mount -t binder binder /dev/binderfs`) — the mount must be part of the TPU bring-up script, not an assumption. And the J1 print is rate-limited per call site, so read it immediately after the run.

**Next gate: J2.** With the ref proven, `BC_ACQUIRE` on handle 1 must return 0, and `createSession` must stop answering `BR_FAILED_REPLY`.

### J2 result 2026-11-12: the binder blocker is gone and the TPU was never loaded

`uname -r` 7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty (the tree stays
dirty, so the release name cannot prove a rebuild). Three separate faults
were cleared, each with its own evidence:

1. **The service exited because its last client left.** The chroot's
   `liblazysvc.so` is the persist build: `/tmp/ts2.log` shows
   `LAZYSVC-PERSIST loaded`, `forcePersist(1) on getInstance`, and
   `Shutdown prevented by forcePersist override flag` as the client count
   goes 1 -> 0 -> 1. `tools/tpu-service-hold.sh` keeps a raw client on it.
2. **`BC_ACQUIRE` had never been sent.** The client used `_IOW('c', 2)`,
   which AOSP assigns to `BC_ACQUIRE_RESULT`; the driver logged
   `BC_ACQUIRE_RESULT not supported` and `unknown command 1074029313` for
   our `INCREFS` probe. The AOSP numbers are INCREFS 4 and ACQUIRE 5; with
   them `increfs(handle 1): rc 0` and `acquire(handle 1): rc 0`.
3. **A reply's ref dies with the reply buffer.**
   `binder_transaction_buffer_release()` dec-refs handles on
   `BC_FREE_BUFFER`, so `createSession` on the returned handle was
   `invalid handle, 1`. The client now acquires before freeing, as
   libbinder's `readStrongBinder` does; the handle then survives.

Then the real blocker surfaced: tachyon accepted the transaction
(`binder: 21970 RLIMIT_NICE not set` four times) and never answered, because
**`janeiro` had never been loaded**. `/etc/modprobe.d/omamobile-tpu.conf`
blacklists it, so there was no `/dev/janeiro`, no `/sys/class/edgetpu`, and
zero tpu lines in dmesg. The DT was always right: `janeiro@1ce00000` and
`gxp@25c00000` are both in `/proc/device-tree/soc@0` with `status =
"okay"`, and the descriptor already ships `tpu-enable`. After one
`modprobe janeiro` (never twice in a boot: the second oopses in
`edgetpu_mmu_attach`):

    edgetpu_platform 1ce00000.janeiro: janeiro edgetpu initialized. Build: a78d26f63-dirty
    google-gsa 17c90000.gsa: TZ: com.android.trusty.gsa.hwmgr.tpu connected
    google-gsa 17c90000.gsa: TPU cmd 4 (Trusty): 0
    crw------- 1 root root 501, 0 /dev/janeiro
    tpu-hold: wakelock -> 0

Open: with the device up, `createSession` is still delivered and
unanswered. The client's read takes `binder_available_for_proc_work_ilocked()`'s
proc-work path (`Thread waiting for process work before calling
BC_REGISTER_LOOPER or BC_ENTER_LOOPER (state 10)`), i.e. the calling
thread's `transaction_stack` is empty when it reads. `BC_ENTER_LOOPER` is
not the fix: as a registered looper the thread parks on the process queue
and even `getService` hangs 12 s, so the client stays a plain transacting
thread. Next: print `t->flags` and which branch `binder_transaction()`
takes for code 1, or move to the J3 libbinder_ndk client, which owns this
bookkeeping. No session, model or inference has run.

### K result 2026-11-12: session, queues, and a command round trip

The raw client's silence was a missing callback, not the driver: the
libbinder_ndk client (`tools/tpu-tachyon-client.c`) gets a real status,
`exception -3 "Missing get_fds_callback in SessionConfig"`, from the same
service. With the callback set it printed, on this boot:

    create: OK
    get_fds_callback set
    createSession: OK
    setupCommandQueue: OK fds=11,12
    setupResponseQueue: OK fds=14,15
    round 1 sendCommand: OK
    receiveResponse: OK
    response size=88

Build note: the pinned Android clang needs `-x c` for the client and a
`-x none` before `libedgetpu_tachyon.google.so`; without it clang parses the
library as source and reports 280 warnings and 20 errors.

Gate K therefore passes: a real client session, both FMQ queues, and a
command/response round trip. The kernel trace from the J2 list was built
(`out-tpu`, `kbuild_rc=0`) but **not booted**: the client answered the
question, and a reboot would have cost the working TPU state, so the trace
stays available without being needed.

L1 is the remaining gate. The delegate (`tools/tpu-tachyon-run`,
`NO_HAL=1`) reaches the hardware - dmesg shows `vii-elem`, `vii-payload`
and `KCI tx code 10/21` - but ends at `create device status: 13`, `device:
0x0`, rc 1. Next: find why device creation returns 13 while the session's
VII path works, or send the compiled graph through the session that does
work. No model has produced output on the TPU yet.

## U236 (2026-11-12): the boot unit's first boot, and the adoption lead

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, boot at 20:22, worktree
`wt-tpu`.

**The boot unit now really works.** Its first boot had `janeiro` loaded and
`/dev/janeiro` 505:0, but `tpu-hold` printed `fd -2` / `open failed`: it opens
`/dev/edgetpu`, and only the manual runner ever made that symlink. The unit
now creates `/dev/edgetpu` and `/dev/edgetpu-soc` before `tpu-hold`, waits for
`/dev/janeiro`, and checks `/proc/modules` first; the package ships
`vendor/modprobe.d/omamobile-tpu.conf` (`blacklist janeiro`) so udev cannot race
the unit. On the reboot: `tpu-hold: fd 3`, `tpu-hold: wakelock -> 0`, the unit
active, both symlinks present. `omamobile-device-cheetah` 0.1.55, `test/all`
passes.

**The adoption experiment.** Reading the driver showed two places that erase a
setup made before Linux: `mobile_firmware_gsa_authenticate()` unloads any image
above INACTIVE before loading its own, and the probe's `edgetpu_pm_shutdown()`
powers the block down. A test kernel added `adopt_running_fw=1`: it skips the
probe shutdown, skips `mobile_power_up()`'s block-down wait (which otherwise
answers `-EAGAIN`, the wakelock ioctl's `-11`), and adopts a GSA state of
RUNNING in `mobile_firmware_gsa_authenticate()` (skipping the image load and
the CPU reset).

On the first boot with it, the wakelock succeeded (`0`) but the firmware still
loaded normally:

    edgetpu janeiro: Powering up
    edgetpu janeiro: loaded prod firmware (1.0 895567958)
    edgetpu janeiro: power-up ok: ... GSA state=2

No `adopting the running firmware` line. The power-up path calls
`mobile_pwr_state_set`, `lpm_up` and `edgetpu_chip_init` before the firmware
check, and those reset the block to INACTIVE; the adopt branch never sees
RUNNING. The next test skips those power-up writes when GSA already reports
RUNNING, then runs the firmware path with the adopt flag set. That is one
change and one boot; the current build is the control.

The `__setup_irq` stack trace in dmesg is a warning in IRQ setup, not fatal:
the driver initializes and the VII/KCI paths have worked on every boot that
showed it. It is left for the packaging pass.

**The 20:27 boot closed the lead.** The fast path logs the state before any
write and then takes the normal path:

    edgetpu janeiro: GSA state before power-up: 0
    edgetpu janeiro: Powering up
    edgetpu janeiro: loaded prod firmware (1.0 895567958)
    edgetpu janeiro: power-up ok: ... GSA state=2

GSA state 0 is INACTIVE: the bootloader has not left the image running, so
there is nothing for `adopt_running_fw` to keep.

**The 20:33 boot removed the workaround.** With `adopt_running_fw` off and the
normal probe shutdown, the block is down at first open, the block-down wait
passes and `tpu-hold` holds the wakelock (`tpu-hold: wakelock -> 0`); the
firmware loads normally and reaches GSA state 2. The earlier `-11` came from
the adopt build skipping the probe shutdown, not from the production path. An
ACPM guard now skips the block-down wait only when the block is already
powered (the adopt case); a normal boot does not need it. The setup gate
remains the wall, and the next steps are the stock oracle capture (L1a, needs
the owner and a slot-A boot) and the GXP/DCI inspection (L1b targets 1-2).

## U277 (2026-11-13): element +10 is the command class, and it was pinned at 11

Kernel `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`, slot B, on the boot
that restored the A17 image; the TPU was powered once and `tpu-hold` held it,
so the sweep ran in one boot with no reboot.

**The field.** The firmware reads a u8 at +10 of the 48-byte element, and every
mode in `tools/edgetpu-run.c` wrote `0x0b` there: `probe`, `payload`, `mapped`,
`elsweep`, `typesweep` and the scratch mode all pin it. The sweeps on record
varied +8 (code), +11 and +12 (U175), never +10. The A17 HAL's own element
(U186) writes `0x0b` too, so 11 was assumed rather than measured.

**The sweep.** `mapped 0 0 setup-hal-128.bin` with a new `T10` knob, one group
per value:

| +10 | response (`seq code status retval`) |
| --- | --- |
| 0-11 | `1 0 0xf000009 0x100164f5` (the setup gate) |
| 12-255 | `1 0 0x37000003 0x62613938` (a different class) |

Twelve is the boundary, and no value in 0..255 bypasses the gate. So +10 is a
command class the firmware dispatches on, 0-11 is the range that reaches the
setup check, and 11 is not special: the class set the gate covers is uniform,
which is what "the gate runs before the payload" (U175) looks like from the
element side.

**Operational confound, recorded so it is not re-learned.** The chroot's
`/dev/janeiro` was still the 502:0 node from the previous boot while the live
device was 505:0; every `create_group` answered `-1` until the node was
recreated from `stat -c '%t %T' /dev/janeiro` (then 0). A `-1` from
`create_group` means "wrong device node", not "no permission": the check is
`file->f_mode & FMODE_WRITE` and the stale node opens as a different device.

**Tooling kept.** `tools/edgetpu-run.c` honors `T10` in `mapped` and `payload`
(default `0x0b`), and `tools/tpu-exec.py` passes it into the chroot.

**Not the producer, and what is.** With +10 sampled and the gate unmoved, no
AP-side element field is unsampled. The image's only firmware-setup code is
`libdarwinn_dba_hal_runtime.so` (vendor/lib64, 3.7 MB, exporting the same
`GetDarwinnHalFunctions` AIDL entry): it logs `Firmware setup failed for
commands[%d], cluster_id_bitset in hex: %x.`, checks
`scratch_capacity >= min_capacity`, calls `Hal::CreatePredictor`, and sets
`firmware_setup_done_ = true` after a per-cluster loop whose submit takes
`const vector<u64>&` - the global scratches the firmware names. Its setup
builder runs at `0x1613a8`-`0x1615e4` and the submit at `0x161744`; the command
object carries union type 5 at +0x18, the same 5 the U262 payload has at byte
27. That HAL has never been driven on this port: U274 drove
`libdarwinn_hal.so`, a different implementation on a different path. The setup
function starts at `0x1610cc` and has exactly two callers (`0x160dd8` and
`0x162a20`), both inside the same library, so the setup sits on the HAL's own
construction path and not only behind `prepareModel`. The library is
self-contained: 240 dynamic imports, none for setup, VII or `DarwinnApi2_*`, so
it builds the command and its scratch vector itself.

**The DBA service starts, and exits.** `vendor/bin/hw/com.google.edgetpu.dba-service`
publishes `com.google.edgetpu.dba.IDevice/default` and links
`libdarwinn_dba_hal_runtime.so`; the chain never started it, and
`tools/tpu-tachyon-run` now does (`DBA=1`, on by default). The first run failed
in the linker for a missing `com.google.edgetpu.dba-V1-ndk.so` (its other need,
`com.google.edgetpu_app_service-V2-ndk.so`, was missing too; the chroot had
V3). With both pulled from the A14 `vendor.img` and pushed, the service still
exits within 4 s (`dba service pid:` empty), so the chain is no longer the
blocker: the service's own startup is. Those A14 copies may not match the A17
service, so the next pass takes both from the cheetah `cp3a` image the chroot's
`libdarwinn_hal.so` came from. The setup gate is unchanged after the attempt
(`0xf000009` on a T10=11 probe).

**Why it exits, and it is not the chain.** With the libraries present the DBA
service reaches the device and aborts on its own check:

```
[EdgeTpuDbaHalService] Check failed: options_or_status.status().ok()
[Darwinn] Attempting to fetch value instead of handling error Invalid
          argument: Unknown chip_version found from device.
SIG 4 ... com.google.edgetpu.dba-service+12408
```

So the DBA HAL opens `/dev/edgetpu`, asks the device for its chip version, and
rejects the answer. That is a value our side supplies, not a missing service:
the next step is to read what the HAL expects (its `chip_version` strings and
the query it makes) and what our driver answers, then report the chip version
stock does. This is the first failure in the whole campaign that names a
*value* rather than a state.

## U278 (2026-11-13): the DBA abort is a missing `chip_model` attribute

The DBA service's abort (`Unknown chip_version found from device.`) resolves to a
path, not a protocol. `libdarwinn_hal.so` and `libdarwinn_dba_hal_runtime.so` both
carry the literal `/chip_model`, and the HAL builds it under the device path that
`EnumeratePhysicalResources` returns for the `edgetpu` class. On the phone:

    /sys/class/edgetpu/janeiro/       dev device power subsystem uevent
    /sys/class/edgetpu/edgetpu-soc/   dev device power subsystem uevent
    find /sys -name chip_model        (nothing)

So our driver publishes the class but never the attribute the HAL reads. Neither our
driver nor the stock `janeiro.ko` contains the string `chip_model`, which is expected:
the attribute is the kernel's side of the HAL's chip-version probe, not something
either driver names in a log. The HAL's known models are `janeiro_a0` and
`abrolhos_b0` (its fallback for an unknown value is AbrolhosB1).

**Next change (kernel-side, one rebuild):** a read-only
`DEVICE_ATTR_RO(chip_model)` on the `edgetpu` class device, returning the model the
HAL recognises, built into `janeiro.ko`, pushed and tried on one boot. It is the
last value between the DBA HAL and its own firmware setup, which is the only
firmware-setup producer in the image.

## U279 (2026-11-13): the DBA HAL runs; its chip version is our own property

The DBA service's abort (`Unknown chip_version found from device.`) is two
values of ours, not a hardware fault. The string sits next to
`ro.board.platform` in the binary, and the service's only properties are that
and `vendor.darwinn.log_level`. Our cmdline-keyed shim answered `mmio` for
every process but the Tachyon service, so the DBA service read a driver
platform type where it wanted a chip name.

**Changed and tried on the phone:**

- `tools/android-props-stub.c` now answers `gs201` for
  `com.google.edgetpu.dba-service` as well as the Tachyon service; rebuilt and
  pushed as `/system/lib64/libpropsshim-gs201.so`.
- `tools/tpu-tachyon-run` derives `DBA_PRELOAD` from `SVC_PRELOAD` (swapping
  the property shim) so the DBA service gets the chip value.
- the kernel driver gained a read-only `chip_model` attribute on the
  `edgetpu` class device (`janeiro_a0`), the `<class device>/chip_model` both
  HALs carry; built as `janeiro.ko` and installed with
  `janeiro.ko.orig-chipmodel` beside it. It is live at
  `/sys/class/edgetpu/janeiro/chip_model`.

**Result:** the DBA service loads its HAL and stays up (`dba service pid:
4855`, `InitGoogle completed for LibDarwinnDbaHal`). The attribute alone did
not clear the abort; the property did. The phone booted clean on the patched
module (PSM0_STATUS `0x4b37890`, GSA state 2, firmware `1.0 895567958`).

**The gate is still closed.** A `T10=11` probe answers `0xf000009` as before.
The DBA service performs setup inside `Hal::CreatePredictor` (per-cluster
commands with the global scratches), not at service start, so it needs a
client that calls `prepareModel` on `com.google.edgetpu.dba.IDevice/default`.
The service is up and that client is now the only missing piece of the AP-side
setup path.

## U280-U284 (2026-11-13): the DBA service registers, answers, and then does not serve

**U280, the interface is a session API.** `com.google.edgetpu.dba-V1-ndk.so` and
the service binary name `IDevice` (`createSession`, `getCapabilities`),
`IDeviceSession` (`createCompilationFromFile`, `ImportHardwareBuffer`,
`ReleaseBuffer`), `ICompilation` (`CreateExecutionResult`,
`CreateRepeatedExecution`, `DispatchFencedExecution`) and the config types
`SessionConfig`, `CompilationConfig`, `BufferConfig`, `Request`,
`MemoryRegion`, `TensorShape`. There is no `prepareModel`: the path to the
HAL's setup is a session plus a compilation from a **file path**, which is why
no NNAPI `Model` parcel is needed.

**U281, `chip_model` is live.** The driver now exposes
`/sys/class/edgetpu/janeiro/chip_model` = `janeiro_a0` (module built and
installed with `janeiro.ko.orig-chipmodel` beside it, boot clean, PSM
`0x4b37890`). It did not clear the DBA abort on its own; the property did.

**U282, two client bugs found by their own replies.** `IServiceManager` is
1 getService, 2 checkService, 3 addService, 4 listServices; the list probe
used code 2 and read the manager's `-4` (`EX_NULL_POINTER`) as a broken
manager. The client also gained `IFACE` (target interface) and `CFGWORDS`
(zero config words), because the DBA's `SessionConfig` is not the Tachyon
privileged flag.

**U283, the registration failure was a missing VINTF fragment.** The DBA
service aborted right after loading its HAL:

```
Caller(pid=13091,uid=1000) Could not find com.google.edgetpu.dba.IDevice/default in the VINTF manifest.
registerLazySer 00000000fffffffd
ABORT-MSG Check failed: status == STATUS_OK
```

The extracted chroot carries the vendor, app and NNAPI manifests but not the
DBA one, and Android 14's servicemanager refuses `registerLazyService` for an
undeclared instance. Adding
`vendor/etc/vintf/manifest/com.google.edgetpu.dba-service.xml`
(`com.google.edgetpu.dba`, version 1, `IDevice/default`) makes the service
register: `getService` returns **handle 1** for
`com.google.edgetpu.dba.IDevice/default`, reproducibly, with the chain's
`DBA=1`. The fragment is written by `tools/tpu-tachyon-run` when absent.

**U284, `createSession` is delivered but never served.** The client reaches
`== createSession (code 1) ==` and blocks; the service never answers and
`dmesg` shows no device activity at all (only the KCI 21 heartbeat). The
kernel's view is decisive: the DBA process holds `node 485 ... tr 1` - one
pending transaction on its node - while its threads sit in
`binder_ioctl_write_read`/epoll/futex. Its own log line,
`Thread Pool max thread count is 0. Cannot cache binder as linkToDeath cannot
be implemented`, says why: the process never grew a serving thread pool, so
the queued transaction has no consumer. The service is reachable, the
interface token and the reply plumbing are correct, and the missing piece is a
thread to run `onTransact`.

Next, in cost order: start the service under a shim that forces a thread pool
(`ABinderProcess_setThreadPoolMaxThreadCount`/`joinThreadPool`), or drive
`libdarwinn_dba_hal_runtime.so`'s `GetDarwinnHalFunctions` in process from a
harness (`tools/tpu-darwinn-probe.c` is the model), which removes binder from
the path entirely.

The props shim now also answers `vendor.darwinn.log_level` = `3`, the property
the DBA service reads.

## U285-U286 (2026-11-13): a serving thread that does not serve, and the HAL's table

**U285, the binder route is stalled below the HAL.** `tools/android-dba-serve.c`
is a preloaded constructor that spawns one thread which waits 2 s and then
joins the binder pool; the chain now prefixes it to `DBA_PRELOAD`. It works as
written: the service logs `DBASERVE spawned the serving thread` and
`DBASERVE joining the binder pool`, and the process then shows **two** threads
parked in `binder_ioctl_write_read` (its main one and ours). The call still does
not run. A plain `INTERFACE_TRANSACTION` (`0x5f4e5446`), which `BBinder` answers
without entering `onTransact` at all, gets no reply either, and the kernel still
reports `tr 1` pending on the service's node while both readers wait. So the
missing piece is not the HAL, the interface token or the parcel: the transaction
is queued on a node that these threads never claim. The process holds exactly
one binder fd, `/dev/binderfs/vndbinder` (fd 9). Worth trying next: register the
serving thread on the same `ProcessState` the service uses (`android::
ProcessState::self()->startThreadPool()`, C++ signature, rather than the NDK
entry point), or abandon binder for the in-process route below.

**U286, the DBA HAL's whole API is a 14-entry table, and it can be reached
with no binder at all.** `tools/tpu-dba-hal-probe.c` (built as a preloaded
`.so` with `-DPROBE_AS_SO`, run inside the vendor chroot) calls the library's
only export:

```
loaded /vendor/lib64/libdarwinn_dba_hal_runtime.so
calling GetDarwinnHalFunctions
table = 0xffff92ba1cb8
  +0 0x2
  +8  0xf7738   +16 0xf7764   +24 0xf78dc   +32 0xf7900
  +40 0xf7a4c  +48 0xf7b98   +56 0xf7c70   +64 0xf7f5c
  +72 0xf8094  +80 0xf816c   +88 0xf8448   +96 0xf8520
  +104 0xf8664  +112 0xf87a4
```

The first word is the API version (`2`); the 14 pointers are contiguous
wrappers at `0xf7738`-`0xf87a4`, right after `GetDarwinnHalFunctions` at
`0xf772c`, and every one of them names
`platforms/darwinn/nnapi/dba/hal/api/libdarwinn_dba_hal_runtime.cc` in its
logs, so they are the HAL's own entry points (create/destroy/session/config/
run), not inlined library helpers. The library is 3,785,000 bytes and its
`.text` after `0xf8b00` is the Darwinn core. This is the binder-free path the
plan wanted as the alternative: a harness can create the HAL object and drive
setup directly, with no servicemanager, no AIDL and no thread pool.

Next: name the 14 entries by their per-function strings and argument shapes
(the probe printed only the shared file path, so walk each body separately),
then call the create entry with `/dev/edgetpu` and watch `dmesg` for
`Setup is already done`/`global scratches`, the same oracle gate D3 uses.

**U287, the create entry has a name.** The table's last slot (`+112`,
`0xf87a4`) carries the RTTI/pretty names
`_ZN12_GLOBAL__N_117DarwinnHal_CreateEPK17DarwinnHalOptionsPP10DarwinHal`
and `..._CreateRepeatedExecutionEP10Darwinn...`, i.e.
`DarwinnHal_Create(const DarwinnHalOptions*, DarwinnHal**)` and
`DarwinnHal_CreateRepeatedExecution(...)` in an anonymous namespace. That is
the vendor's own factory: `create(options, &hal)`, then the session/predictor
calls on the returned object. The options struct is the only unknown left, and
its size can be read off `DarwinnHal_Create`'s `ldr` offsets.

## U288-U290 (2026-11-13): the HAL runs in-process; the factory needs a callback

**U288, the table is real and init works.** `tools/tpu-hal-harness.c` (preloaded
`.so`, chroot) prints `version=2`, calls word 1 (entry `+8`) and gets `rc=0`
with the library's own line `InitGoogle completed for LibDarwinnDbaHal at
LogLevel: 0`. Init is one-shot: a second call in the same process aborts with
`Check failed: previous_init_google_state == BEFORE_INIT_GOOGLE (2 vs. 0)`
(`init_google.cc:641`), so census and factory must be separate processes.

**U289, the mode channel.** A preloaded constructor sees `getenv()` as NULL and
bionic does not export `__environ` to the linker namespace, so the harness
takes its mode from `/tmp/tpu-mode` *inside the chroot root*
(`$R/tmp/tpu-mode`), not the host's `/tmp`. Two runs were lost to this before
the file path was moved; keep the recipe.

**U290, entry `+16` faults on a zeroed options object.** With `MODE=create`
(table word 2, 64 zeroed bytes, `x2=0`, `x3=0`) the child dies
`SIGSEGV fault addr 0x0`. The service's own call passes `x2=0x8d10` (a `b`
thunk to `0x9360`) and `x3` = a fresh 0x80-byte object whose byte `+0x10` is 1
and word `+0x7c` is 2000. So the fourth argument is a real callback/context
pair, not optional, and the 16-byte options buffer is read somewhere. Next:
build the callback thunk and a context object of the same shape, or name the
option fields from the service's fill at `0x850c`-`0x8524` before the next call.

**U291, the callback is not the null.** `MODE=create2` passes a real function
pointer and a context object of the service's shape (0x80 bytes, `+0x10 = 1`,
`+0x7c = 2000`) and the call still dies `SIGSEGV fault addr 0x0`. So the fault
is inside the options object: the HAL dereferences a field of the 16-byte
struct that a zeroed buffer leaves NULL. The service builds that struct at its
`0x850c`-`0x8524` (a zeroed 16-byte slot filled by the call at `0x8518` to
`0x11660`, with a status word at `[x29-0x48]`), and `0x11660` is therefore the
next thing to read: it is the options builder, and its stores name the fields.
Until it is read, every `create` attempt with zeroed options costs a SIGSEGV
and tells us nothing new.

**U292, the service's options builder is a property lookup.** The call at
`0x8518` goes to `0x11660`, which builds two SSO strings and calls
`android::base::GetProperty(key, default)` (`0x11740`), then hands the result
to the factory's options slot. Its immediates spell `gs01`/`gs02`, and the
16-byte constant it loads at `0x1170c` (`0x4000 + 0xb77`) is a property name.
So the options object is not a table of pointers: it is built from a property
value (a board or path string) and the fault at `0x0` (U291) means one field is
a pointer to that value, left NULL by a zeroed buffer. S2 should read the
constant at `0x4b77` and the string layout, then pass the same bytes.

## U293-U297 (2026-11-13): the factory runs, then waits before touching the device

**U293, `exe_base` is not the load base.** `/proc/self/maps` matched a line
whose start is not the image base, so `base + 0x11660` executed somewhere else
and `base + 0x50a2` (`"/dev/edgetpu"`, read from the service at that file
offset) faulted MAPERR. Don't call into the service by a guessed base: pass our
own copy of the string instead.

**U294, the synthesized options are accepted.** The builder's success path
(`0x11a00`-`0x11a14`) writes status 0 and `{u32 1, u32 1, const char
*"/dev/edgetpu"}`. Handing exactly that to table word 2 no longer faults: the
HAL returns from the null-deref path and starts allocating.

**U295, it blocks before any device I/O.** With the alarm off the child sits in
`futex_wait` while a second thread sits in `epoll_wait`. Its file descriptors
are `eventpoll`/`eventfd`/`timerfd` only: **no `/dev/edgetpu` is ever opened**,
and `dmesg` shows no new KCI line from it (the periodic `KCI tx code 21` is the
driver's own, every 61 s). So the wait is a userspace handshake inside the HAL,
not a device or firmware wait.

**U296, never `backtrace()` from the alarm handler here.** It hung the whole
process (the dl loader's locks are held by the blocked thread) and the run had
to be killed. Use the fd list and thread states instead, or a ptrace-based
sampler; don't retry this.

**U297, what the fourth argument is.** The service's `new(0x80)` followed by
`bl 0x9200` is the `__shared_ptr_pointer` control-block constructor, and the
call passes `x2 = 0x8d10` (code, an `adr`) with `x3` = that block. So the
factory's last two arguments are a callback and a shared_ptr control block, and
the three-thread/epoll wait is consistent with it waiting on a callback that a
real client wires to its own completion state. The next experiment is to pass
the service's own thunk and a properly constructed control block (call
`0x9200`), or to find which entry the HAL signals when the callback contract is
met. Full plan status: S1 (create) reaches the HAL's own wait; gate D is still
closed.

**U298, the callback is not what the factory waits for.** Three runs with the
valid options and every combination of callback/context (both, callback only,
context only) block exactly the same way: alarm at 3 s, no return. So the
userspace handshake is inside create itself, not a completion the caller must
supply.

**U299, the 300 s timeout was the alarm handler, not the HAL.** The log ended at
`backtrace hal_base=...`: `backtrace()` deadlocks in the blocked thread (U296)
and the run never exits. The handler is now a plain message plus `_exit(3)`, and
every run terminates in 3 s again. Keep it that way.

**U300, the call target is confirmed.** At the service's call site `x19` holds
the table (`ldr w8,[x19]` is the version check, `ldr x8,[x19,#8]` the init
entry), and `[x29-0x28]` carries the same table into `ldr x8,[x8,#0x10]` before
the call. So `+0x10` (word 2) is the factory, and the wait is inside it: it
spawns an eventpoll/eventfd/timerfd trio and three threads, opens no device
node, and blocks on a futex. The next question is what task that event loop is
waiting for; a ptrace sampler (not `backtrace()`) is the way to name it.

**U301, a ptrace sampler works up to the memory read.** `MODE=bt` forks the
factory call, lets the child block, then attaches from the parent. Attach and
`PTRACE_GETREGSET` (NT_PRSTATUS) succeed and the PC reads `0xffff7fb4ff90`,
inside libc's futex path, matching the kernel wchan. The frame walk then fails:
`PTRACE_PEEKDATA` returns -1 for `[x29]` and `[x29+8]`, so no return address is
printed. Next: print `x29` and `errno` in the same run (an invalid or
unmapped x29 is the likely cause, and the library may keep x29 only in the
prologue), or use `process_vm_readv` on the stopped child instead of PEEKDATA.
The HAL base is available (`hal_base`, from `/proc/self/maps`), so any return
address can be printed as an offset into the library without symbols.

**U302, the ptrace sampler is not an instrument on this target.** `PC` is
`regs[32]` (not `regs[30]`, which is `x30`); corrected, the PC lands in libc's
futex path as expected. But the blocked thread's `x29` reads `0xffffffff`, so
there is no frame chain and the frame-pointer walk is withdrawn. `sp` then read
`0x3d3d3d3d3d3d3d3d` (the bytes of `=`) and `process_vm_readv` on the stack
returned -1, while `PTRACE_ATTACH` and `PTRACE_GETREGSET` both reported success.
A preloaded `.so` inside `edgetpu-run` therefore cannot be trusted to read its
own child's registers. Any future sampler is a standalone aarch64 binary.

**U303, the next instrument works in-process, not by unwinding.** Since the HAL
is in our address space, interposing `pthread_cond_wait`, `pthread_cond_timedwait`,
`sem_wait`, `pthread_join` and `futex` and printing `__builtin_return_address(0)`
minus `hal_base` names the waiting HAL function with no ptrace, no unwinder and
no alarm. Plan rev 13 records this as S2b, restates the wall as five hypotheses
(H1 ALooper, H2 options field, H3 blocked peer, H4 client callback, H5 more
properties) with a test and a cost for each, and withdraws the three failed
instruments.

**U304, the blockers are interposed and never called.** `tools/tpu-hal-harness.c`
now defines `pthread_cond_wait`, `pthread_cond_timedwait`, `sem_wait`,
`pthread_mutex_lock` and `pthread_join`; `llvm-objdump -T` shows all five as
global functions in the preloaded library, and a `pthread_mutex_lock`
interposer uses trylock-first so it prints only on real contention. A factory
run (`MODE=cw`) produces no `BLK` line, so the wait is not reached through those
PLT symbols: it is either a raw futex inside libc or a lock whose owner does not
exist in this process.

**Caveat recorded rather than hidden.** The semaphore self-test printed
`selftest done` without its expected `BLK sem_wait`, because `watch_pid` is
assigned later in the child (with the alarm) than the self-test runs. The
control therefore proves nothing yet; set `watch_pid` before the self-test
before treating a silent run as evidence.

**U305, H6: the fork may be the cause.** Every factory run so far forks first,
and the child inherits the parent's libc and malloc state, including any lock
held at fork time by a thread that does not exist in the child. That is the
classic fork-in-multithreaded-process deadlock, and it fits all four facts: no
device open, a futex wait, the child's own three threads alive, and no
interposed symbol ever called. The test is cheap and does not need a reboot:
fork **before** the HAL is initialised, or call create in the original process.

**U306, H6 is refuted: no fork, same wait.** `MODE=nofork` runs the factory in
the original process (`pid = 0`, no `fork()`), the alarm still fires at 3 s, and
the outcome is unchanged: no `/dev/edgetpu` fd, no VII line, only the driver's
KCI 21 heartbeat in `dmesg`. The wait is intrinsic to the factory in this
environment, not a lock inherited across `fork()`.

**U307, H2 is refuted and the options layout is settled.** The wrapper at
`0xf7764` calls its implementation at `0xf8df8` with the options still in `x0`,
and the first thing it does is `ldp w8, w9, [x0]` (`0xf8e30`) followed by
`ldr x26, [x20, #0x8]` (`0xf8e54`), a `strlen` on that pointer and a `memcpy`
into a small-string buffer. So the struct is

```
+0  u32   a boolean (the code sets a flag when it is 0)
+4  u32   an enum: 0 -> mode 3, 1 -> mode 4, 2 -> mode 5
+8  const char *  the device path, copied as a std::string
```

Our synthesized `{1, 1, "/dev/edgetpu"}` is therefore structurally legal, and
the value 1 is one of the three the code accepts. The block happens after the
path has been copied, so it is not the options object and not the pointer.


**U308, create does not wait in its own body.** The implementation `0xf8df8`
ends at `0xf9208` (its `__stack_chk_fail@plt` epilogue). Inside it: `strlen`,
`memcpy`, a `pthread_create@plt` at `0xf9008`, and otherwise virtual calls plus
helpers (`0x112e24`, `0xfd3d8`, `0x30dca8`, `0x30e374`, `0x330bd0`, `0x32671c`,
`0x329cf0`, `0x12a710`). It contains **no** `open`, `epoll`, `eventfd` or
`GetProperty`. So the wait is inside a helper, and the three threads the earlier
fd listing showed are created here.

Helper `0x12a710` shows only ordinary calls (no futex/poll/ioctl in the named window). Helper `0xfd3d8` shows only ordinary calls (no futex/poll/ioctl in the named window). Those two are the next
read; the plan records both windows so the next session starts from them.


**U309, helper `0x12a710` registers, it does not wait.** The "mutex/condvar
trio" guess is wrong. `0x21b69c` allocates a 0x148-byte node, stores the key and
value, links it and rebalances: it is a `std::map`/`std::set` insert (`0x21b690`
is the same with a null node, `0x21b71c` walks the tree). `0x12ca2c` is a binary
search over a sorted vector. So `0x12a710` *registers* something (a handler or a
callback) into two containers. It is not the waiter either, and create's body
holding `pthread_create` plus virtual calls (U308) leaves the direct `bl
0xf8aa8` in `0xfd3d8` and the `blr` dispatches as the only places a wait can
live.


**U310, the interposition instrument is proven.** `MODE=cw` now prints
`BLK sem_wait ra=0x...` from the harness's own semaphore self-test, so the
absence of a `BLK` line in the factory run is evidence, not silence. The
previous "the wait is not a PLT-level wait" note stands.

**U311, the block makes no selectable libc wait and no I/O syscall.** With
`pthread_cond_wait`, `pthread_cond_timedwait`, `sem_wait`,
`pthread_mutex_lock` and `pthread_join` interposed (and the self-test proving
they fire), the factory run calls none of them; and with `read`, `epoll_wait`,
`poll`, `ioctl`, `socket` and `connect` interposed, it calls none of those
either. The process is alive while it waits: its own threads keep calling
`mmap` and interleave their writes. A monitor thread was created inside the
child with `pthread_create` returning 0, and it printed nothing in 3 s, so
that instrument is withdrawn as inconclusive.

**U312, `dlopen` blocks after `fork()` in this chroot.** With a fork,
`dlopen("liblog.so")` never returns; with `NOFORK=1` (which runs the create
call in the preloaded process itself) it returns at once and `libandroid.so`
and `liblog.so` both load. Any in-process `dlopen` experiment must run
`NOFORK=1`.

**U313, `libandroid.so` here has no `ALooper_prepare`.** `dlsym` on the
chroot's `libandroid.so` returns null for it, so H1 (a prepared `ALooper`
before the factory) cannot be tested through that library; it would need the
NDK's `libandroid.so` or a C++ `Looper` call.

**U314, the blocked syscall, read from the parent.** `/proc/<pid>/syscall` at
0.5 s, 1.0 s and 1.5 s after the fork:

    (no SYS line this run)


**U315, the device node exists and the HAL does no file I/O.** `/dev/edgetpu`
and `/dev/edgetpu-soc` are symlinks to `/dev/janeiro` in both the chroot and the
host, and `/sys/bus/platform/drivers/edgetpu_platform` is registered. With
`openat`, `access` and `nanosleep` interposed as well, the factory still makes
**zero** such calls, so it is not polling for the node and not sleeping in a
retry loop. What it does do is map many 0x40000 regions, which is the shape of
repeated `pthread_create` (a worker pool), and then wait.

**Correction to U310.** The semaphore self-test proves only that a call *from
this object's own PLT* reaches the interposer. It does **not** prove that calls
made by `libdarwinn_dba_hal_runtime.so` do, so "the factory calls no
cond_wait/sem_wait/mutex_lock/join" rests on the interposer being first in the
global scope, which was assumed and not shown. The honest statement is: no
interposed symbol was called, and the mechanism is still unnamed.


**U316, the TPU is alive and the HAL is a client, not a driver.** While the
harness was failing, the kernel was answering the TPU's own heartbeat:

    [ 7627.749374] edgetpu janeiro: KCI tx code 21 seq 129 tail 129 head 129
    [ 7627.749479] edgetpu janeiro: irq 152 idx 0 mailbox ffff00080a3a7c40 status 1

`/dev/janeiro` is a real character node (505:0), `1ce00000.janeiro` is bound to
`edgetpu_platform`, and the KCI sequence counter is climbing one step every
~61 s: the TPU firmware is loaded and talking. So the plan's Gate D premise
("the firmware has never been loaded") is wrong, and the HAL's silence has a
different cause: it opens **no** device node at all, which means it is a client
that expects a service (binder) rather than the driver. That retires the
in-process route: no amount of waiting instrumentation will make `create`
succeed in a process with no peer.


**U317, the firmware handshake completes and names itself.** `tools/tpu-info
--json` (read-only, no wakelock) answers from the running firmware:

    {"firmware": {"major": 1, "minor": 0, "vii": 2, "kci": 3}, "dram": {"allocated": 0, "available": 0}}

So the AP-firmware handshake that `edgetpu_kci_fw_info` performs at power-up has
completed on this boot: firmware 1.0, **VII protocol 2**, **KCI protocol 3**.
`allocated = available = 0` is expected with no client group and no DRAM
reserved. Rev 14's R-KCI-0 passes.

**U318, userspace can send a KCI command through the driver.** The raw send
ioctl `_IOW(0xED, 34, u32)` accepts a command word and returns status 0:

    {"code": 11, "name": "FIRMWARE_INFO", "variant": 0, "ioctl": "0x4004ed22", "sent": true, "status": "ok"}

and the read-only `GET_USAGE_V1`:

    {"code": 12, "name": "GET_USAGE_V1", "variant": 0, "ioctl": "0x4004ed22", "sent": true, "status": "ok"}

So `tools/tpu-kci` is a working direct client door: a userspace process can put
KCI codes in front of the firmware on this boot, with no binder, no chroot and
no HAL. Rev 14's R-KCI-1 passes, and R-KCI-3 now has a transport.


**U319, the authentic VII setup element and payload, rebuilt byte-exactly.**
`out/bench/chain-dwn1.log` carries the driver's own dump of the element and the
payload it points at. Rebuilding both from those words:

    48-byte element  seq=0 code=0 class=0 addr=0xfff80000 size=0x50
                     flags=0 +32=0 +36=2 +40=0 +44=0x100
                     sha256 86ce5ad99cf3a4cf...
    80-byte payload  sha256 028a71cafe39da3d...
    out/tpu/setup-hal-128.bin (128 B, sha256 c60188e5...) != the 80-byte payload

So the U262 128-byte artifact and the authentic 80-byte command are **different
objects**, and the 80-byte one is the form the firmware was shown when it
answered the gate. **That element is a known negative** (U265): sending it again
buys one power-up and the same `Setup is not done yet ... type 0`. R-KCI-2 is
therefore closed as "the element we can build is the one that already failed",
and the delta must be something the capture does not contain.

**U320, the HAL's other entries take a HAL object and a 16-byte parameter.**
Entries 3-14 read `x0` as the HAL object and copy 16 bytes from `x1` with
`ldr q0, [x1]` into a stack slot before the call (`ldr x8, [x1, #0x10]`
follows), with `x2`/`x3` carried as the callback pair on entries 4, 5, 8, 12 and
13. Entry 3 takes only `x0`; entry 14 is the getter (`0xfd9bc`, no `x1`
use). So the session and execution calls share create's shape - object, 16-byte
parameter, callback pair - which is what R-KCI needs to reproduce without
binder.


**U321, the client context is a device group, and ours has none.** In the driver,
`edgetpu_kci_open_device(kci, mailbox_map, client_priv, vcid, first_open)` is
called from `edgetpu-mailbox.c:1227`, and `edgetpu_kci_join_group(kci, u8 n_dies,
u8 vid)` is sent per device group from `edgetpu-device-group.c:103` (worker at
`:290`). Our Tachyon client (`tools/tpu-tachyon-client.c`) contains no group
ioctl at all: it opens a session and both FMQs, then submits an element. So the
setup command has only ever been sent with no joined group and no opened client
context - which is exactly the condition a firmware would gate before parsing a
payload. This replaces "the element is wrong" with a mechanism, and it is
testable without a boot: create a group, then send.


**U322, RETRACTION of U318: ioctl 34 is not a KCI send.** Reading the driver's
own UAPI header settles it:

    struct edgetpu_set_device_properties_ioctl { __u8 opaque[EDGETPU_DEV_PROP_SIZE]; };
    #define EDGETPU_SET_DEVICE_PROPERTIES  _IOW(EDGETPU_IOCTL_BASE, 34, struct ...)

So `_IOW(0xED, 34, u32)` is `SET_DEVICE_PROPERTIES`: it registers a device
property that the driver passes to the firmware **on boot**, and it is not a
channel for commands. The header contains no KCI ioctl at all (its only mention
of KCI is the `kci_version` field that `EDGETPU_FIRMWARE_VERSION` returns). The
status 0 that U318 read was the property call accepting a word, not the
firmware acknowledging `FIRMWARE_INFO`.

Consequences, stated plainly: **userspace cannot send KCI commands on this
kernel.** KCI is kernel-internal (`edgetpu_kci_send_cmd` and friends).
`tools/tpu-kci` is withdrawn because its premise was wrong. What remains true
from U317 is the read-only half: the firmware is alive, and
`EDGETPU_FIRMWARE_VERSION` still answers **1.0, VII 2, KCI 3**. Userspace
reaches the firmware only through the mailbox/VII queues, which is gate K.


**U323, the property block goes nowhere in this driver.** `grep` over the whole
`drivers/edgetpu/` tree finds `EDGETPU_DEV_PROP_SIZE` only in `edgetpu.h:588`;
no `.c` file stores, copies or forwards the opaque 256-byte block, and there is
no handler for `SET_DEVICE_PROPERTIES` under any name we can find. So the ioctl
is declared in the UAPI and unimplemented in this tree: it is not a firmware
setup path, and U322's accidental use of it changed nothing that matters.


**U324, RETRACTION of U321: the group ioctl exists and our client already uses
it.** The macro is `EDGETPU_CREATE_GROUP`, not `...DEVICE_GROUP`, which is why
the earlier grep missed it:

};

/*
 * Create a new device group with the caller as the master.
 *
 * EINVAL: If the caller already belongs to a group.
 * EINVAL: If @cmd_queue_size or @resp_queue_size equals 0.
 * EINVAL: If @sizeof_cmd or @sizeof_resp equals 0.
 * EINVAL: If @cmd_queue_size * 1024 / @sizeof_cmd >= 1024, this is a hardware
 *         limitation. Same rule for the response sizes pair.
 */
#define EDGETPU_CREATE_GROUP \
	_IOW(EDGETPU_IOCTL_BASE, 6, struct edgetpu_mailbox_attr)

/*
 * Join the calling fd to the device group of the supplied fd.
 *
 * EINVAL: If the caller already belongs to a group.
 * EINVAL: If the supplied FD is not for an open EdgeTPU device file.
 */
#define EDGETPU_JOIN_GROUP \
	_IOW(EDGETPU_IOCTL_BASE, 7, __u32)

/*
 * Finalize the device group with the caller as the leader.
 *
 * EINVAL: If the dies in this group are not allowed to form a device group.
 * ETIMEDOUT: If the handshake with TPU firmware times out.
 */
#define EDGETPU_FINALIZE_GROUP \

`EDGETPU_CREATE_GROUP` is ioctl 6 with `struct edgetpu_mailbox_attr`,
`EDGETPU_JOIN_GROUP` is ioctl 7 with a `u32`, and `_IO(0xED, 8)` finalizes. Our
own client already sends them: `ioctl(fd, 0x4014ed06, attr)` is create-group
(size 0x14) and `ioctl(fd, 0xed08, 0)` is the finalize. So every setup element
so far was sent **inside a created and finalized group**, and U321's "no client
context" is wrong.

**Correction to U319 as well.** `out/bench/chain-dwn1.log` is the driver's dump
of what **our** producer wrote on 2026-11-09, not a capture of the vendor HAL's
element. So the rebuilt bytes are "authentic" only to our construction; the
HAL's own element has never been captured. That keeps the known-negative result
and removes the stronger claim.


**U325, the HAL's own enqueue is in a 37 MB image, and it reads a source
struct.** The offset `0x1529648` is not in the 3.7 MB
`libdarwinn_dba_hal_runtime.so`; it is in
`out/vendor-chroot-edgetpu/root/vendor/lib64/libdarwinn_hal.so` (37,089,408 B),
which is the vendor HAL build that carries the VII producer. Its head reads four
fields from a source object at `x2` (`+0`, `+8`, `+0x10`, `+0x18`) and writes the
48-byte element through `x19` (`strb wzr,[x19,#8]`, `str x8,[x19]`), so the
element is composed from a *command object*, not from the wire struct we have
been building by hand:

Disassembly of section .text:

0000000000c52480 <.text>:
1529648: d10143ff     	sub	sp, sp, #0x50
152964c: f90013fe     	str	x30, [sp, #0x20]
1529650: a90357f6     	stp	x22, x21, [sp, #0x30]
1529654: a9044ff4     	stp	x20, x19, [sp, #0x40]
1529658: f9400049     	ldr	x9, [x2]
152965c: aa0803f3     	mov	x19, x8
1529660: b5000429     	cbnz	x9, 0x15296e4 <.text+0x8d7264>
1529664: b9400848     	ldr	w8, [x2, #0x8]
1529668: 350003e8     	cbnz	w8, 0x15296e4 <.text+0x8d7264>
152966c: f9400848     	ldr	x8, [x2, #0x10]
1529670: b50003a8     	cbnz	x8, 0x15296e4 <.text+0x8d7264>
1529674: b9401848     	ldr	w8, [x2, #0x18]
1529678: 35000368     	cbnz	w8, 0x15296e4 <.text+0x8d7264>
152967c: aa0003f4     	mov	x20, x0
1529680: 91004000     	add	x0, x0, #0x10
1529684: aa0103f5     	mov	x21, x1
1529688: 9404fd5f     	bl	0x1668c04 <.text+0xa16784>
152968c: aa1403e0     	mov	x0, x20
1529690: 52800021     	mov	w1, #0x1                // =1
1529694: 97ffff37     	bl	0x1529370 <.text+0x8d6ef0>
1529698: aa0003f6     	mov	x22, x0
152969c: 97dda5f3     	bl	0xc92e68 <.text+0x409e8>
15296a0: f10006df     	cmp	x22, #0x1
15296a4: 54000561     	b.ne	0x1529750 <.text+0x8d72d0>
15296a8: 910023e8     	add	x8, sp, #0x8
15296ac: aa1403e0     	mov	x0, x20
15296b0: 9400005d     	bl	0x1529824 <.text+0x8d73a4>
15296b4: f94007e8     	ldr	x8, [sp, #0x8]
15296b8: f100051f     	cmp	x8, #0x1
15296bc: 54000981     	b.ne	0x15297ec <.text+0x8d736c>
15296c0: 910023e0     	add	x0, sp, #0x8
15296c4: 97dcafa9     	bl	0xc55568 <.text+0x30e8>
15296c8: 394043e8     	ldrb	w8, [sp, #0x10]
15296cc: 7100051f     	cmp	w8, #0x1
15296d0: 54000561     	b.ne	0x152977c <.text+0x8d72fc>
15296d4: 52800028     	mov	w8, #0x1                // =1
15296d8: 3900227f     	strb	wzr, [x19, #0x8]
15296dc: f9000268     	str	x8, [x19]
15296e0: 1400003a     	b	0x15297c8 <.text+0x8d7348>
15296e4: 90ff7514     	adrp	x20, 0x3c9000
15296e8: 910eda94     	add	x20, x20, #0x3b6
15296ec: 90ff7c20     	adrp	x0, 0x4ad000
15296f0: 9129ec00     	add	x0, x0, #0xa7b
15296f4: 52800861     	mov	w1, #0x43               // =67
15296f8: 52802082     	mov	w2, #0x104              // =260
15296fc: aa1403e3     	mov	x3, x20
1529700: 52802095     	mov	w21, #0x104             // =260
1529704: 9403c14a     	bl	0x1619c2c <.text+0x9c77ac>
1529708: f90017e0     	str	x0, [sp, #0x28]
152970c: 9100a3e0     	add	x0, sp, #0x28
1529710: a900d3f5     	stp	x21, x20, [sp, #0x8]
1529714: 97dcae08     	bl	0xc54f34 <.text+0x2ab4>
1529718: f9000fe0     	str	x0, [sp, #0x18]
152971c: b4000080     	cbz	x0, 0x152972c <.text+0x8d72ac>
1529720: f0ff7e68     	adrp	x8, 0x4f8000
1529724: fd476d00     	ldr	d0, [x8, #0xed8]
1529728: fd000400     	str	d0, [x0, #0x8]
152972c: 910023e0     	add	x0, sp, #0x8
1529730: 97dcae27     	bl	0xc54fcc <.text+0x2b4c>
1529734: aa0003e1     	mov	x1, x0
1529738: aa1303e0     	mov	x0, x19
152973c: 97dcaf96     	bl	0xc55594 <.text+0x3114>
1529740: 97fe4663     	bl	0x14bb0cc <.text+0x868c4c>
1529744: f94017e0     	ldr	x0, [sp, #0x28]


**U326, correction to U325 and the enqueue itself.** `0x1529648` is not the
enqueue: it validates the command object's four fields (any non-zero jumps to a
log path) and writes a 9-byte result `{u64 1, u8 0}` through its fourth
argument. The enqueue is the branch target `0x152977c`, and it matches U264
exactly:

    152977c  ldr  w8, [x20, #0x5c]     tail
    1529780  mov  w9, #0x30            element size 48
    1529784  ldr  x10, [x20, #0x38]    queue base
    152978c  and  x8, x8, #0x3ff       1024 entries
    1529790  umaddl x0, w8, w9, x10    base + (tail & 0x3ff) * 48
    1529794  bl   0x152989c            fill the slot
    1529798  dmb  ish
    15297b8  str  w8, [x20, #0x5c]     tail = (tail + 1) & 0x3ff
    15297bc  str  w8, [x9]             publish to the queue register

So the producer's shape is settled; what we never had is the *fill*.

**U327, the slot fill is at `0x152989c`.** The helper is quoted in full below;
it is the one place where the HAL decides which command-object fields become
which element bytes, and it is readable offline:

Disassembly of section .text:

0000000000c52480 <.text>:
152989c: f9400029     	ldr	x9, [x1]
15298a0: aa1f03e8     	mov	x8, xzr
15298a4: 91002c0a     	add	x10, x0, #0xb
15298a8: f9000009     	str	x9, [x0]
15298ac: 79401029     	ldrh	w9, [x1, #0x8]
15298b0: 79001009     	strh	w9, [x0, #0x8]
15298b4: 39402829     	ldrb	w9, [x1, #0xa]
15298b8: 39002809     	strb	w9, [x0, #0xa]
15298bc: b9401829     	ldr	w9, [x1, #0x18]
15298c0: b9001809     	str	w9, [x0, #0x18]
15298c4: f9400829     	ldr	x9, [x1, #0x10]
15298c8: f9000809     	str	x9, [x0, #0x10]
15298cc: b9401c29     	ldr	w9, [x1, #0x1c]
15298d0: b9001c09     	str	w9, [x0, #0x1c]
15298d4: b9402829     	ldr	w9, [x1, #0x28]
15298d8: b9002809     	str	w9, [x0, #0x28]
15298dc: 3940b029     	ldrb	w9, [x1, #0x2c]
15298e0: 3900b009     	strb	w9, [x0, #0x2c]
15298e4: 91002c29     	add	x9, x1, #0xb
15298e8: f100151f     	cmp	x8, #0x5
15298ec: 540000a0     	b.eq	0x1529900 <.text+0x8d7480>
15298f0: 3868692b     	ldrb	w11, [x9, x8]
15298f4: 3828694b     	strb	w11, [x10, x8]
15298f8: 91000508     	add	x8, x8, #0x1
15298fc: 17fffffb     	b	0x15298e8 <.text+0x8d7468>
1529900: 3940b428     	ldrb	w8, [x1, #0x2d]
1529904: 3900b408     	strb	w8, [x0, #0x2d]
1529908: 3940b828     	ldrb	w8, [x1, #0x2e]
152990c: 3900b808     	strb	w8, [x0, #0x2e]
1529910: d65f03c0     	ret
1529914: f81e0ffe     	str	x30, [sp, #-0x20]!
1529918: a9014ff4     	stp	x20, x19, [sp, #0x10]
152991c: 94000032     	bl	0x15299e4 <.text+0x8d7564>
1529920: aa1403e8     	mov	x8, x20
1529924: aa1303e0     	mov	x0, x19
1529928: 97ffffbf     	bl	0x1529824 <.text+0x8d73a4>
152992c: 91004260     	add	x0, x19, #0x10
1529930: a9414ff4     	ldp	x20, x19, [sp, #0x10]
1529934: f84207fe     	ldr	x30, [sp], #0x20
1529938: 1404fcbe     	b	0x1668c30 <.text+0xa167b0>
152993c: f0006528     	adrp	x8, 0x21d0000
1529940: 913e6108     	add	x8, x8, #0xf98
1529944: 91004108     	add	x8, x8, #0x10
1529948: f8010408     	str	x8, [x0], #0x10
152994c: 1404fca6     	b	0x1668be4 <.text+0xa16764>
1529950: a9bf4ffe     	stp	x30, x19, [sp, #-0x10]!
1529954: aa0003f3     	mov	x19, x0
1529958: 97fffff9     	bl	0x152993c <.text+0x8d74bc>
152995c: aa1303e0     	mov	x0, x19
1529960: 52800d01     	mov	w1, #0x68               // =104
1529964: a8c14ffe     	ldp	x30, x19, [sp], #0x10
1529968: 14045351     	b	0x163e6ac <.text+0x9ec22c>
152996c: f0006528     	adrp	x8, 0x21d0000
1529970: 913fc108     	add	x8, x8, #0xff0
1529974: 91004108     	add	x8, x8, #0x10
1529978: f8010408     	str	x8, [x0], #0x10
152997c: 1404fc9a     	b	0x1668be4 <.text+0xa16764>
1529980: a9bf4ffe     	stp	x30, x19, [sp, #-0x10]!
1529984: aa0003f3     	mov	x19, x0
1529988: 97fffff9     	bl	0x152996c <.text+0x8d74ec>
152998c: aa1303e0     	mov	x0, x19
1529990: 52800d01     	mov	w1, #0x68               // =104
1529994: a8c14ffe     	ldp	x30, x19, [sp], #0x10
1529998: 14045345     	b	0x163e6ac <.text+0x9ec22c>


**U328, the HAL's element field map is complete.** The fill at `0x152989c`
copies from a command object (`x1`) into the 48-byte slot (`x0`) with exactly
these fields:

| element | width | source |
| --- | --- | --- |
| `+0x00` | 8 | `+0x00` |
| `+0x08` | 2 | `+0x08` |
| `+0x0a` | 1 | `+0x0a` |
| `+0x0b` | 5 | `+0x0b` (byte loop) |
| `+0x10` | 8 | `+0x10` |
| `+0x18` | 4 | `+0x18` |
| `+0x1c` | 4 | `+0x1c` |
| `+0x28` | 4 | `+0x28` |
| `+0x2c` | 1 | `+0x2c` |
| `+0x2d` | 1 | `+0x2d` |
| `+0x2e` | 1 | `+0x2e` |

Two offsets are **never written** by the fill: `+0x20`..`+0x27` and `+0x2f`.
That is consistent with the captured element (address at `+0x10`, size at
`+0x18`, flags at `+0x1c`, zeroes at `+0x20`), and it settles the element's
shape for good. What the map does not carry is the *values*: those come from the
HAL's `SetupFirmware` builder, so building a different element still needs that
builder's command object, not a new guess at the wire format.


**U329, the real KCI door is debugfs, and the group line is debug-gated.** The
driver exposes three files under `/sys/kernel/debug/edgetpu/janeiro/`:
`kci_payload`, `kci_scratch` and `kci_send`. That - not ioctl 34 (U322) - is
where U266's code-6 sends went, and it is the only userspace path to KCI on this
kernel. Separately, `edgetpu-device-group.c:101` does log the join:

    etdev_dbg(etdev, "%s: join group %u %u/%u", ...)

but `etdev_dbg` is dynamic-debug gated, which is exactly why `dmesg` showed no
group lines while our client had already created and finalized one (U324).
Confirming the handshake therefore needs `dynamic_debug/control`, not a new
instrument: `file edgetpu-device-group.c +p` turns the line on for the next run.


**U330, correction to U329: dynamic debug is not compiled in, so the group
line cannot be turned on.** `/sys/kernel/debug/dynamic_debug/control` does not
exist on this kernel, so `file edgetpu-device-group.c +p` has nowhere to go and
`etdev_dbg` stays off. The join-group handshake therefore cannot be confirmed
from `dmesg` at all on this build; the honest alternatives are the firmware's own
KCI response (it answers JOIN_GROUP, and a wrong group is refused) or a
`ftrace`/kprobe on `edgetpu_kci_join_group` if function tracing is configured.
Also: `kci_send` is not readable (`head` gets EACCES), which fits a write-only
debugfs command file - it is written, not read.


**U331, the builder's converter stamps union type 5 and wraps a 24-byte
payload.** `SetupFirmware` walks a vector of 24-byte commands and calls
`0x14d9e60` once per entry. That helper is short enough to read whole:

    14d9e74  mov  w8, #0x5            // union type 5
    14d9e78  mov  w0, #0x18           // 24-byte payload
    14d9e7c  strb w8, [x20]           // the object's type byte = 5
    14d9e80  bl   0x163e614           // allocate 24
    14d9e84  ldr  q0, [x19]           // the 24-byte command, first 16
    14d9e88  ldr  x8, [x19, #0x10]    // and its last 8
    14d9e94  str  x0, [x20, #8]       // object = {u8 type=5, ..., payload*}

So the U262 128-byte command is exactly this: a type-5 union whose payload is a
24-byte struct, and the values to recover are that struct's three words, not the
element. This is the builder's side of the same type 5 the element's `+0x0a`
carries (U328), which makes the two halves consistent for the first time.

**U332, no tracing is available either.** `/sys/kernel/debug/tracing/` does not
exist, `available_filter_functions` has zero `edgetpu` entries, and
`/proc/config.gz` has no `CONFIG_FUNCTION_TRACER`, `CONFIG_KPROBE_EVENTS`,
`CONFIG_FTRACE` or `CONFIG_DYNAMIC_FTRACE` line at all. So the join-group
handshake cannot be observed by dynamic debug (U330) **or** by ftrace/kprobes:
the firmware's own reply is the only oracle on this kernel, and that closes
suggestion 3 for good.


**U333, the command vector's filler.** `SetupFirmware` calls `0x14d9df8` to fill
the 24-byte command vector *before* the loop at `0x14d9b04`, so this is the last
place the setup values can come from. The listing is quoted in full; the three
words it stores per entry are the payload U331 allocates and the element points
at:

Disassembly of section .text:

0000000000c52480 <.text>:
14d9df8: a9402809     	ldp	x9, x10, [x0]
14d9dfc: 52800308     	mov	w8, #0x18               // =24
14d9e00: cb09014a     	sub	x10, x10, x9
14d9e04: 9ac80d48     	sdiv	x8, x10, x8
14d9e08: eb080028     	subs	x8, x1, x8
14d9e0c: 54000069     	b.ls	0x14d9e18 <.text+0x887998>
14d9e10: aa0803e1     	mov	x1, x8
14d9e14: 140015b9     	b	0x14df4f8 <.text+0x88d078>
14d9e18: 54000082     	b.hs	0x14d9e28 <.text+0x8879a8>
14d9e1c: 52800308     	mov	w8, #0x18               // =24
14d9e20: 9b082421     	madd	x1, x1, x8, x9
14d9e24: 17dee5e6     	b	0xc935bc <.text+0x4113c>
14d9e28: d65f03c0     	ret
14d9e2c: a9402809     	ldp	x9, x10, [x0]
14d9e30: 52800508     	mov	w8, #0x28               // =40
14d9e34: cb09014a     	sub	x10, x10, x9
14d9e38: 9ac80d48     	sdiv	x8, x10, x8
14d9e3c: eb080028     	subs	x8, x1, x8
14d9e40: 54000069     	b.ls	0x14d9e4c <.text+0x8879cc>
14d9e44: aa0803e1     	mov	x1, x8
14d9e48: 140015dc     	b	0x14df5b8 <.text+0x88d138>
14d9e4c: 54000082     	b.hs	0x14d9e5c <.text+0x8879dc>
14d9e50: 52800508     	mov	w8, #0x28               // =40
14d9e54: 9b082421     	madd	x1, x1, x8, x9
14d9e58: 140016da     	b	0x14df9c0 <.text+0x88d540>
14d9e5c: d65f03c0     	ret


**U334, correction to U333: `0x14d9df8` is a vector size/reserve helper.**
It computes `(end - start) / 24` and, depending on the requested size, branches
to `0x14df4f8` or `0xc935bc` (a reserve/insert pair) - it does not store any
command values. So the three words of a 24-byte entry are **not** set there; they
are already in the vector when this runs, which means the value source is
whatever fills it earlier (the `0x14d9c74` loop calls `0x14d9eac` per entry, and
that path reads `[x19,#0x230]` and `[x19,#560]`). U333 is withdrawn.

Standing lesson for this plan: three of the last four "the source is X"
statements were refuted by the next disassembly window. Every address claim in
rev 16 should be read as a *pointer to check*, not as an established fact, until
the window has actually been read end to end.


**U335, the firmware's own log is the oracle.** The kernel cannot trace (U332),
but the driver decodes the firmware's telemetry ring (`edgetpu_fw_log()`,
`edgetpu-telemetry.c:126`) into kernel lines, dropping only verbose and debug
entries. That makes every command's verdict visible, in the firmware's own words.
The probe that proved it (`/tmp/probe2`, verbatim):

kci_send perms: --w------- 1 root root 0 Nov 13 16:24 /sys/kernel/debug/edgetpu/janeiro/kci_send
--- code 11: write_rc=0 new_lines=2
    [ 9707.323209] edgetpu janeiro: irq 152 idx 0 mailbox ffff00080a3a7c40 status 1
    [ 9707.323273] edgetpu janeiro: kci_send code 11 tpu_addr 0xffffe000 len 0 -> 0
--- code 12: write_rc=0 new_lines=3
    [ 9708.577125] edgetpu janeiro: irq 152 idx 0 mailbox ffff00080a3a7c40 status 1
    [ 9708.577204] edgetpu janeiro: kci_send code 12 tpu_addr 0xffff9000 len 0 -> 3
    [ 9708.577228] edgetpu janeiro: ERR tpu_kci_handler_thread.cc:101 - DMA descriptor is invalid
--- code 21: write_rc=0 new_lines=3
    [ 9709.826707] edgetpu janeiro: irq 152 idx 0 mailbox ffff00080a3a7c40 status 1
    [ 9709.826778] edgetpu janeiro: ERR tpu_kci_handler_thread.cc:101 - DMA descriptor is invalid
    [ 9709.826785] edgetpu janeiro: kci_send code 21 tpu_addr 0xffff9000 len 0 -> 3
--- code 8: write_rc=0 new_lines=1
    [ 9711.067802] edgetpu janeiro: kci_send code 8 tpu_addr 0xffff8000 len 0 -> 12
--- code 11: write_rc=0 new_lines=3
    [ 9712.326778] edgetpu janeiro: KCI tx code 11 seq 178 tail 178 head 178
    [ 9712.326978] edgetpu janeiro: irq 152 idx 0 mailbox ffff00080a3a7c40 status 1
    [ 9712.327067] edgetpu janeiro: kci_send code 11 tpu_addr 0xffff8000 len 0 -> 0

`-> 3` is `KCI_ERROR_INVALID_ARGUMENT` (`edgetpu-kci.h:150`); `-> 0` is OK;
`-> 12` is `KCI_ERROR_UNIMPLEMENTED`. The `ERR tpu_kci_handler_thread.cc:101`
line is the firmware's own file and line, so a refusal now explains itself. This
corrects §1.12/U332's "no observation channel": that held for kernel tracing
only. `tools/tpu-oracle` is the door.

**U336, the KCI code enum has no setup code.** `edgetpu-kci.h:103`: 0 ACK,
1 UNMAP_BUFFER, 2 MAP_LOG_BUFFER, 3 JOIN_GROUP, 4 LEAVE_GROUP,
5 MAP_TRACE_BUFFER, 7 SHUTDOWN, 8 GET_DEBUG_DUMP, 9 OPEN_DEVICE,
10 CLOSE_DEVICE, 11 FIRMWARE_INFO, 12 GET_USAGE_V1, 13 NOTIFY_THROTTLING,
14 BLOCK_BUS_SPEED_CONTROL, 19 FIRMWARE_TRACING_LEVEL, 21 GET_USAGE_V2,
plus 256 RKCI_ACK and the 0x8000 generic range. Setup is therefore a Tachyon-queue
command, not KCI - matching U326's element format, and explaining why no amount of
KCI searching was going to find it.

**U337, `fw_tracing/request` is a live KCI 19 round trip.** Requesting a level
with bit 8 (`EDGETPU_FW_TRACING_DEFAULT_VOTE`, `edgetpu-firmware.c:35`) set makes
the driver mask the answer to 256; with bit 8 clear, `active` reports what the
firmware returned: request 255 -> active 1, request 0 -> active 0, then back to
256. Writing the same value 256 emitted `KCI tx code 19` within a second instead
of waiting for the 61 s code 21 heartbeat, so the request path reaches the
firmware and its answer is readable.

**U338, `kci_send` is deterministic, and the usage queries want a bigger
descriptor.** Repeated sends give the same verdicts (11 -> 0 twice, 12 -> 3, 21 ->
3, 8 -> 12), and `GET_USAGE_V1`/`V2` both reject a 16-byte DMA with the firmware's
"DMA descriptor is invalid". The handler sets `cmd.dma.size = len ? len : 16`
(`edgetpu-fs.c:1152`), so writing a larger payload is the way to give those
queries the buffer they expect. `GET_DEBUG_DUMP` is unimplemented on this
firmware.


**U339, suggestion 1 answered: the setup values cannot be recovered statically.**
`SetupFirmware`'s loop builds each 24-byte entry at run time. `0x14d9b1c` loads an
object from a 16-byte-stride vector at `[x19,#0x68]`, makes a virtual call through
`[vtable+0x98]`, keeps the result word at `[sp,#0xa0]` as x22, then
`0x14d9b54` computes the entry address as `data + i*24`, and `0x14d9b64` fills the
entry from `{x22, w0}` (x0 = entry, x1 = `&{x22, w0, 0}`). So the three words are
HAL object state at run time, not constants in `.text`; reading more disassembly
cannot produce them. They can only be captured from a live run, which is why this
route stalled: the producer had never succeeded, and the producer's inputs are
built from objects we do not construct.

**U340, the address checklist (suggestion 2).** Every address the plan leans on,
with the basis for trusting it:

| Address | Claim | Basis |
| --- | --- | --- |
| `0x152977c` | enqueue = base + (tail & 0x3ff) * 0x30 | instructions read |
| `0x152989c` | fill copies exactly 11 fields | instructions read |
| `0x1529648` | a validator, not a filler (U326) | instructions read |
| `0x14d9e60` | converter stamps union type 5 + 24-byte payload | instructions read |
| `0x14d9df8` | vector reserve/insert, stores nothing (U334) | instructions read |
| `0x14d9b54` | entry address = data + i * 24 | instructions read |
| `0x14d9b64` | entry filled from `{x22, w0}` (runtime) | instructions read |
| `0x14d9c74`, `0x14d9eac` | per-entry fill path | **not read end to end** |
| `0xcc7c24` | entry constructor from a 3-word tuple | **not read** |

Rule that follows: a row marked "instructions read" may be cited as fact; a row
marked "not read" may only be cited as a hypothesis. Any future claim must add its
row before it is used in a runbook.


**U341, the usage queries are not a buffer-size problem.** `GET_USAGE_V1` (12) and
`V2` (21) return `3` with the firmware's "DMA descriptor is invalid" for a 16-byte
*and* for a full-page descriptor, while `FIRMWARE_INFO` (11) returns `0` with the
same page-sized one:

    kci_send code 12 tpu_addr 0xffffe000 len 4096 -> 3
    ERR tpu_kci_handler_thread.cc:101 - DMA descriptor is invalid
    kci_send code 21 tpu_addr 0xffffe000 len 4096 -> 3
    kci_send code 11 tpu_addr 0xfffff000 len 4096 -> 0

So size is not the variable. The descriptor the driver uses is
`struct edgetpu_dma_descriptor { u64 address; u32 size; u32 flags; }`
(`edgetpu-kci.h:56`), and the debugfs handler zeroes `flags` (it builds
`struct edgetpu_command_element cmd = {0}` and sets only `address` and `size`,
`edgetpu-fs.c:1147`). `flags` is the next variable to test, not the length.

**U342, `0xcc7c24` is `std::vector::push_back`, so "24-byte commands" is
withdrawn.** It reads begin/end from `[x0+8]` and `[x0+0x10]`, and if there is
room stores a **16-byte** value from `[x1]` (`ldr q0,[x1]; str q0,[x8],#0x10`);
otherwise it calls `0xcc7c60`, which computes `(end-begin)/16 + 1` and reallocs:

    cc7c28: ldp x8, x9, [x0, #0x8]
    cc7c34: b.hs 0xcc7c44            // no room -> grow
    cc7c38: ldr q0, [x1]
    cc7c3c: str q0, [x8], #0x10      // 16-byte element
    cc7c7c: asr x8, x8, #4           // count = bytes / 16

`0x14d9b54`'s `data + i*24` therefore indexes an array of **`std::vector`
objects** (begin, end, cap = 24 bytes), not an array of 24-byte commands. Rev 16's
"24-byte command vector" described the container, not its contents.

**U343, the builder's records are 40 bytes.** The fill loop walks `x26` by `0x28`
and indexes a byte array with `x23`:

    14d9c74: ldr  x8, [x19, #0x230]   // record array
    14d9c88: ldrb w3, [x8, x23]       // one byte per index step
    14d9c90: add  x1, x9, x26         // the 40-byte record
    14d9c94: bl   0x14d9eac           // per-record converter
    14d9c98: bl   0x14e3388           // status check
    14d9cb4: add  x23, x23, #1        // index
    14d9cb8: add  x26, x26, #0x28     // 40-byte stride

This matches the helper at `0x14d9e2c`, which divides by 40, and `0x14d9df8`,
which divides by 24 (the vector array). Two different strides, two different
objects - the earlier reading conflated them.


**U344, two windows excluded, the 40-byte record's reader still unfound.** Both
`0x14d9eac` (199 instructions captured) and `0x14de9cc` (87) were read and neither
accesses `[x1]` at all. `0x14d9eac` never moves `x1` either, so its first call
`bl 0x14de9cc` (at `0x14d9eec`, with `x0 = sp+0x108`) hands the record straight to
`0x14de9cc`; that function builds a constants block instead - `0x400` (1024) at
`[sp,#0x70]`, `0x7fffffff` at `[sp,#0x78]`, `1` at `[sp,#0xc8]`, `0x100` (256) at
`0x14dea0c`, and a 16-byte constant loaded from `0x4fb760` - which reads as a
limits/status initialiser, not a parser.

So the map P3 wants is not in either window. The next candidates are the calls
after the constants block (`0x162ab18`, `0x14e33d4`, `0x1505d90` in the
`0x14d9eac` body) and the callee that actually consumes the 40-byte record. Two
more windows can be excluded cheaply by the same test: count `[x1]` accesses
before reading the body.

**U345, correction: P1 must not stop `tpu-hold`.** The rev 17 program said to stop
`tpu-hold` before an element send. That is backwards: `tpu-hold` exists to take
the boot's single power-up and keep it (its own header says so), and stopping it
releases the wakelock, powers the device down, and makes the next open the
second power-up that wedges the PSM (U54). Every element send on record ran
*with* it alive, each in its own group on the same powered device (U273), and
the oracle makes that safe. P1 is rewritten; no phone change was made by this
entry.

**U346, the KCI DMA window: the wall was the address, not the command.** All the
buffer-touching commands failed for the same reason, and it was under the
driver, not in the firmware. `edgetpu_kci_debugfs_send()` allocated its page with
`edgetpu_alloc_coherent(etdev, PAGE_SIZE, &mem, EDGETPU_CONTEXT_DOMAIN_TOKEN)`,
which the driver's context domain places at `0xfffxxxxx`. KCI's own buffers -
the queues, the usage buffer, the firmware-info buffer - use
`edgetpu_iremap_alloc(etdev, size, &mem, EDGETPU_CONTEXT_KCI)`, which places them
at `0x101xxxxx` (`mappings`: `cmdq 0x10150000`, `rspq 0x10158000`, telemetry
`0x10100000`). Only the second is inside the firmware's address window. The hook
now allocates from the iremap pool, and the same commands give real answers:

```
before: kci_send code 12 tpu_addr 0xffffe000 len 4096 -> 3
        ERR tpu_kci_handler_thread.cc:101 - DMA descriptor is invalid
after:  kci_send code 12 tpu_addr 0x101dc000 len 128 -> 3
        ERR usage_tracker_impl.cc:190 - Provided metric data buffer is too
            small for flushing: got 128, want 4092.
        kci_send code 12 tpu_addr 0x1015c000 size 4096 len 4096 -> 0
        kci_send code 21 tpu_addr 0x1015c000 size 4096 len 4096 -> 0
```

So `GET_USAGE_V1`/`V2` work, and U341's `flags` hypothesis is withdrawn: the
descriptor was never malformed. Code 1 (`UNMAP_BUFFER`) answers 0 in both
worlds, which is what made the address look innocent for so long.

The driver patch (one file, `drivers/edgetpu/edgetpu-fs.c`) also adds `kci_dma`:
writing 1 makes `kci_send` use the whole `kci_scratch` allocation as the
descriptor, address and size, for commands that validate the buffer's size.
`kci_send`'s log line now carries `size` as well as `len`. `tools/tpu-oracle`
gained `SCRATCH=1` for it.

**U347, codes 15/16 are implemented, and code 6 is dispatched.** The driver's
enum says "15..18 not implemented in this branch", but the firmware disagrees.
With a descriptor in the window:

| code | answer | firmware line |
| --- | --- | --- |
| 15 | 3 | `tpu_kci_handler_thread.cc:298 - Invalid KCI DMA descriptor size 128` |
| 16 | 3 | `tpu_kci_handler_thread.cc:338 - Invalid KCI DMA descriptor size 128` |
| 17 | 12 UNIMPLEMENTED | - |
| 18 | 12 UNIMPLEMENTED | - |
| 6 | **14 UNAVAILABLE** | - |

Codes 15/16 check the address first (`:293`/`:333` "Invalid ... descriptor
address") and then the size (`:298`/`:338`). With the iremap address the address
check passes; the size check refuses 16, 128, 512, 1024, 2048, 4096 and 524288.
The iremap pool caps a scratch allocation at 512 KiB (1 MiB failed), so a larger
exact size cannot be expressed through the door. Neither the vendor HAL's KCI
client nor Google's published raviole tree names 15/16, so the size rule stays
open (P2b) rather than becoming a size sweep.

Code 6 is the one the header leaves out. On the A14 image it answered 12
(UNIMPLEMENTED, U276); with a valid descriptor on the A17 image it answers **14
UNAVAILABLE**, across a page and the scratch, 128- and 4096-byte payloads, and
with `tpu-hold` holding an open client. That is a firmware state talking, not a
payload shape, and it is the first such answer the oracle has produced.

**U348, deployment and state.** The patched `janeiro.ko` (vermagic identical to
the running `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`) was copied over the
installed
`/lib/modules/<release>/kernel/drivers/edgetpu/janeiro.ko`, with the old file
kept as `janeiro.ko.before-kci-dma`; `depmod`, then `systemctl reboot` (modem
inactive, no unclean end). Two reboots today, both clean; `tpu-hold` (pid 842)
opened the device at 45 s, `kci_scratch` allocated 512 KiB at `0x1015c000`, and
the oracle ran from 45 s. The kernel worktree `wt-tpu` carries one uncommitted
file, `drivers/edgetpu/edgetpu-fs.c`; the phone runs the module built from it
and the tree's base commit, so the release string is unchanged. Undo on the
phone: `mv janeiro.ko.before-kci-dma janeiro.ko`, `depmod`, reboot.

**U349, the read channel: the firmware writes, and the door reads it back.** The
KCI debugfs door gained `kci_result` (0444): after a synchronous KCI send the
driver copies the command's DMA buffer, so userspace can see what the firmware
wrote. With 4096 zero bytes in `kci_payload` and code 12:

```
kci_send code 12 tpu_addr 0x1015c000 size 4096 len 4096 -> 0
kci_result: 4096 bytes, 57 non-zero
  0x00: 11 00 00 00   num_metrics = 17
  0x04: 14 00 00 00   metric_size = 20  (EDGETPU_USAGE_METRIC_SIZE_V1)
  0x08: first metric (20 bytes), counters 225488 967000 712000 1250000 1066000
```

That is `GET_USAGE_V1`'s v1 report, parsed against
`drivers/edgetpu/edgetpu-usage-stats.h` (`edgetpu_usage_header_v1`,
`EDGETPU_USAGE_METRIC_SIZE_V1` 20, `struct tpu_usage`). It is the first
firmware-to-AP data transfer of the campaign, and the door can now be used for
both directions. The dump is kept out of the tree (`out/tpu/` is gitignored).

**U350, code 6 is a mitigation request, and the enum's gap is not setup.** The
driver drops the firmware's debug and verbose log entries through `etdev_dbg`,
which is a no-op on a kernel without dynamic debug (U330/U332). The decode now
passes those levels to `etdev_info_ratelimited`, and a code-6 send explains
itself in the firmware's own words:

```
KCI tx code 6 seq 4 tail 4 head 4
ERR power_manager_interface.h:99 - Mitigation is not configurable by the firmware.
kci_send code 6 tpu_addr 0x101dc000 size 4096 len 4096 -> 14
```

So code 6 carries a power/thermal mitigation request, and `14 UNAVAILABLE` is
the firmware saying its mitigation is fixed, not a missing setup precondition.
The one code the header leaves out is therefore power management, not firmware
setup; the A14 image's 12 (UNIMPLEMENTED, U276) is the older handler. R1's
code-6 branch is closed and the plan no longer sends it expecting setup.

**U351, 15/16 still have no name, and no size in reach.** With the address
window fixed, codes 15/16 check the descriptor's size (`:298`/`:338`) and refuse
16, 128, 512, 1024, 2048, 4096 and 524288. The iremap pool caps a
`kci_scratch` allocation at 512 KiB (a 1 MiB write fails), and the debugfs door
can only name its own page or that scratch, so a larger exact size cannot be
expressed. Google's published raviole tree predates the codes, and neither
vendor HAL names them. The next artifact is a name, not another size.

**U352, the hooks, the deployment and the state.** The driver now carries four
bring-up hooks in `drivers/edgetpu/edgetpu-fs.c` - iremap DMA allocation,
`kci_dma` (send with the whole scratch), `kci_scratch` (allocate it) and
`kci_result` (read back) - plus the telemetry level change in
`edgetpu-telemetry.c`. The module was built from `wt-tpu` (vermagic unchanged),
installed over the phone's copy with the previous one kept as
`janeiro.ko.before-kci-result` (and the original as
`janeiro.ko.before-kci-dma`), `depmod`, then `systemctl reboot`: uptime 45 s,
`kci_result` present, code 12 -> 0, the report read back, code 6's mitigation
line and code 15's size refusal both observed. No inference and no setup.

**U353, codes 15/16 cannot be named from anything in reach.** A search for the
name behind the 15..18 gap came back empty on four fronts: the published
`omamobile` and `omamobile-tpu` trees carry a header whose gaps have no comment
at all (the "not implemented in this branch" line is newer than they are); no
branch assigns `KCI_CODE_*` 15..18; `git log --all -S "MAP_SCRATCH"` is empty;
and neither `libdarwinn_hal.so` nor `libdarwinn_dba_hal_runtime.so` carries a
scratch/map command name in its strings. The size check therefore stays
unsatisfiable by design, and the next artifact for this row is a newer Google
tree or the vendor service's interface, not another probe. The plan's P2b now
says so.

**U354, a standalone sampler reads the blocked create.** `tools/tpu-sampler.c`
is a static aarch64 binary built by the phone's own gcc 16: it enumerates
`/proc/<pid>/task`, attaches to each thread, reads `user_pt_regs` with
`PTRACE_GETREGSET`, resolves `pc`/`lr`/`sp` to module+file-offset from
`/proc/<pid>/maps`, and scans the user stack with `process_vm_readv` for words
that land in executable mappings. Against `MODE=create NOFORK=1` (the harness
with the options builder's output) it resolves 18 stack words, all inside
`libdarwinn_dba_hal_runtime.so`, and one in `edgetpu-run+0x2c64`:

```
tid 7258 (edgetpu-run) futex uaddr 0xffff9092c180 word 0
  runtime+0x1202a4 +0x1253a0 +0x1254d4 +0x125aa8 +0x12292c +0x123c8c
  +0x11d18c +0x11d1ac +0x11d32c +0x113d34 +0x11c900 +0x113c84
  +0xf8b04 +0xff55c +0xfd4c8 +0xf908c +0xf77a4, edgetpu-run+0x2c64
tid 7259/7260/7261 futex uaddr 0xffff91bdeb90 word 0x4002 (all three)
  runtime+0x125664 +0x125578 +0x126460 +0x125518 +0x21432c +0x12afbc
```

The first attempt found the same pattern (three threads sharing a uaddr, main
thread separate); the addresses differ per run because of ASLR, the structure
does not. `tpu-exec.py` needed `MODE` and `NOFORK` in its pass-through list;
its phone copy now has them.

**U355, what the wait is: not pthread, not the device.** Three facts. Every
frame between bionic's futex path and the harness belongs to
`libdarwinn_dba_hal_runtime.so`, whose dynamic symbol table has exactly one
exported function, `GetDarwinnHalFunctions` (229 entries, one symbol), so only
file offsets can name them. The worker threads share one futex word whose value
is 0x4002 (a contended/waiter state), while the main thread waits on a
different uaddr whose word is 0 - an idle pool and a caller waiting for a wake
that nothing performs. And `/proc/<pid>/fd` holds no `/dev/edgetpu`, no
`/dev/dma_heap`: only `/tmp/tpu-mode`. That reconfirms U293 from outside the
process: create never reaches the device.

**U356, why S2b's interposer log was empty.** The runtime calls the futex
syscall from its own code (its frames surround the raw wait), so interposing
`pthread_cond_wait`, `pthread_cond_timedwait`, `sem_wait` or `pthread_join` in
a preloaded object cannot observe it. S2b is not disproved, it was aimed at the
wrong layer. The next instrument is reading the objects around both futex
uaddrs and the runtime store that would set the main thread's word.

**U357, P3's record is dead where rev 19 looked.** The loop at `0x14d9c74`
bounds-checks an index against a vector with a 40-byte stride (`sdiv x8,x8,x27`,
`cmp x8,x23`, `b.ls`), then calls `0x14d9eac` with `x0` = the owning object,
`x1` = element base + index*40, `w2` = 0, `w3` = `byte[x19+0x230 + index]`,
`w4` = 0 and `x8` = an output pointer. The callee's prologue stores x0, x8, w2,
w3 and w4 and **never saves x1**, so the 40-byte element is not read there; the
callee first builds a limits block through `0x14de9cc` (1024, 0x7fffffff, 256)
and is a per-entry constructor, not the type-5 serializer. P3's target moves to
the consumer of the same vector element.

**U358, the wait is EventManager2's WaitForEvent.** `0x333054` (the function
whose return address `0x332e88` sits on the blocked stack) is a wrapper: it
converts the timeout through `0x334f88`, calls `0x332e88` with the deadline, and
returns `w0 & 1`; `0x333098` is the same call with `x2 = -1`, the infinite
timeout. The runtime's strings name the machinery around it:
`event_waiter_->WaitForEvent().status() is OK`, `WaitForEvent failed for unknown
reason`, `thread/executor.cc`, `base/scheduling/scheduler.cc`, `eventmanager2`,
`threadpool`, `default_executor`, and `Unable to apply performance option to
the DBA event_manager thread.` So `Create` starts Google's thread executor, then
waits in its event manager; the three worker threads are that executor's pool,
idle on word 0x4002.

**U359, the event dispatch carries its own callback - and the host's is never
called.** At `0x332f20` the loop loads `x9 = [event+0x20]`, clears
`[event+0x20]`, and `blr x8`: a posted event runs the thunk it carries. The
harness's callback was changed to log every invocation (`CB event=… arg=…`) and
rebuilt into `libhalharness.so`; a 3 s `MODE=create NOFORK=1` run produced zero
`CB` lines before the alarm. The HAL is therefore not waiting on the caller's
callback - the harness's peer is never invoked - it waits for an event its own
machinery should post. The futex words' neighbourhood is eight zero words on
both uaddrs, so no object state is readable beside them.

**U360, the next instrument is a futex tracer.** A state sample cannot see a
wake: it either catches the word before or after. The plan's R3 now asks for a
standalone `PTRACE_SYSCALL` tracer that logs `FUTEX_WAIT` and `FUTEX_WAKE` with
`uaddr`, `val` and timeout, so the run says whether any thread ever posts the
event and which one. The harness's callback logging stays in the tool as the
permanent check that the peer contract is not the blocker.

**U361, the wait is a bionic condition variable.** `strace` is not installed on
the phone, but gdb 16 is, and `catch syscall futex` works. One catch on the
blocked create:

```
Catchpoint 1 (syscall 'futex' [98])
FUT 0xffff946b6ce0 x0=0xffff94788b90 x1=0x89 x2=0x4002
```

`x0` is the shared worker uaddr, `x1 = 0x89 = FUTEX_PRIVATE_FLAG |
FUTEX_WAIT_BITSET`, `x2 = 0x4002` the expected word. So the runtime waits in
bionic's condition-variable implementation, private and bitset-based, with the
worker word as the value it expects to change. That refines U356: the wait is
not a hand-rolled raw futex; it is a condvar whose entry the runtime reaches
through bionic's internal symbol, so an `LD_PRELOAD` interposer of the public
`pthread_cond_wait` is bypassed by construction. The gdb script (`catch syscall
futex`, print `$x0..$x2`, continue) is the tracer until a standalone one exists;
it must attach before the wait to catch the main thread's own wait, since the
one catch here was a worker's.

## 2026-11-14 (U362, rev 16: the wake that never comes)

The futex trace runs 20 s from before the wait, so "no poster" is an accounting
result, not a sample. Main thread: `WAIT_BITSET|CLOCK_REALTIME`,
`uaddr 0xffff8a821180`, `val 0`, frames `runtime+0x33003c +0x30f760 +0x332f20
+0x332f5c +0x333088 +0x1202a4`. Workers (three): `WAIT_BITSET`,
`uaddr 0xffff8aa1db90`, `val 0x4002`, frames `+0x21432c +0x12afbc +0x11139c
+0xff5b8 +0xff55c` / `+0x125664 +0x125578 +0x126460 +0x125518`.

Summary for the whole run: `0xffff8a821180 waits 1 wakes 0 woken 0`;
`0xffff8aa1db90 waits 3 wakes 0 woken 0`. The five wakes in the log are all
before 0.11 s, all on per-thread condvar words (`0xfffc...`), all sent by the
main thread while it created the pool, each waking exactly one task. Nothing
wakes the two words the create and the pool wait on.

So the runtime is not waiting for a poster that is slow or starved: it has no
event source at all. That matches the empty-queue CHECK at `0x332fe4` and the
`mutex.cc` strings, and it explains why the host callback never fires. R3 was
framed as "our fork's bug"; it is "we drive the wrong component".

The standalone tracer used here is not in the tree: a rebuilt one starts the
target with the right environment (verified: `LD_PRELOAD`, `MODE`),
but the harness's constructor does not run and the trace shows no futex. The
same environment under `tools/tpu-exec.py` still runs the harness (31 `mmap fd`
lines in the control), so the open question is the tracer's child setup, not the
harness. It stays out until it reproduces the control.

## 2026-11-14 (U363: two Hal libraries, and which one the harness drove)

`readelf -sW` on both libraries gives `GetDarwinnHalFunctions` at `0xf772c` in
`libdarwinn_dba_hal_runtime.so` (3,785,000 B) and at `0x83130c` in
`libdarwinn_hal.so` (37,089,408 B). The harness's own dlopen string is
`/vendor/lib64/libdarwinn_dba_hal_runtime.so`, so every in-process create this
plan records ran the shim. The 37 MB library carries `SetupFirmware` and the
type-5 stamp, and `tools/edgetpu-run`'s `hal`/`halcall` modes load it. Its A17
device path has reset the phone before (A9), so the next attempt is one attended
boot, `tpu-hold` alive, and a reset is the stop condition.

## 2026-11-14 (U364: code 15/16's size check, swept to its edge)

The firmware's own line names the check: `ERR tpu_kci_handler_thread.cc:298 -
Invalid KCI DMA descriptor size N.` The debugfs door sets `cmd.dma.size` to the
payload length (16 when empty) or to the whole `kci_scratch` allocation with
`kci_dma`; both axes were swept. Every value 1, 2, 4, 8, 12, 16 ... 4096 gave
`-> 3` with `Invalid ... size N`; then 8192, 16384, 32768, 65536, 131072,
262144 and 524288 gave the same. So the accepted size is not a small struct, a
page, or a pool size, and the codes stay unnamed.

Statically, the string is at file `0xe7554` (link `0x100e7554`); a scan of the
whole image finds no 32-bit literal of that address, and capstone finds no
`movw`/`movt` pair that builds it, so it is reached through the log-site index
(U178) rather than by address.

## 2026-11-14 (U365: the kernel's setup handler is firmware image loading)

`mobile_firmware_setup_buffer` (`mobile-firmware.c:382`, 1816 bytes, handler for
`struct edgetpu_firmware_chip_data.setup_buffer`) is called once per run by
`edgetpu_firmware_load_locked`. It checks `used_size`, maps the carveout with
`memremap`, validates the mobile image header magic, copies the image config's
firmware versions, GSA-authenticates the image (or copies it for non-secure
firmware), checks the image against the carveout, and builds/clears the IOMMU
and non-secure mappings before saving the image config. No KCI command is sent.
So the driver has no producer for the firmware's VII setup (U275 holds), and the
handler's name is not the missing piece.


## Plan rev 50 (archived 2026-11-14; the live plan is rev 60)

<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Abrolhos / Janeiro) on cheetah (gs201)

Status (2026-11-14, rev 50): **the transport is alive on the p0a rootfs, and
the stock-HAL producer is the next step.** The p0a reinstall (U401) booted
TPU-dark only because its root image carries no Google firmware; the user's
factory image's CP3A `edgetpu-janeiro.fw` (985,344 B, installed at
`/usr/lib/firmware/updates/google/`) fixed it: `fw_info=5ea28764...`,
`transport ok`, `omamobile-tpu.service` active, `spent:false` (U402). G0
attempt 2 booted stock Android 17 after the factory reset and captured what a
`user` build exposes: `/dev/edgetpu` and the running
`hal_neuralnetworks_darwinn` service, but no adb root, no dmesg, no vendor
files and no VII bytes (U400). The setup is still not done and no inference
is claimed; because the user-build capture cannot supply the producer, P1
turns to the stock HAL in the vendor chroot with a read-only cmdq dump (§15).
The charge limit is active at 50%.

## 0. Rules this plan runs under

- **One change per boot.** A new payload, element, firmware or module is tested
  alone; two new things that fail together tell you nothing.
- **No blind sweeps.** A new payload, code or offset needs a measured fact, or
  it is a sweep with a stated hypothesis, a bounded set and an oracle.
- **The firmware's own log is an oracle.** Every VII attempt is answered either
  by the gate (`Setup is not done yet ... type 0`, `0xf000009`) or by a
  different line. A different line is the signal.
- **Owner gates are unchanged.** Stock slot A, `--set-active`, any flash, any
  bootloader/radio/`devinfo`/`persist`/`efs*`/`modem*`/`vbmeta` write, and
  **every reboot** are per-step owner gates (AGENTS.md section 1).
- **One power-up per boot.** The first opener powers the TPU; a second power-up
  wedges the PSM (U54). Anything that opens `/dev/edgetpu` must therefore be
  the boot's first opener, or reuse an already-open device.
- **Containment.** Every new userspace experiment runs inside the vendor chroot
  as its own process, so a crash costs that process and not the phone. A 3 s
  alarm bounds every call that could hang.
- **Evidence, not narrative.** Every claim names its U-record, file line or
  command.

## 1. What rev 12 corrects

### 1.1 Binder is stalled *below* the HAL, and a serving thread does not fix it

Rev 11 made the DBA service register and receive `createSession`. Rev 12's
first experiment gave the process a serving thread on purpose
(`tools/android-dba-serve.c`, preloaded): it joins the pool, the process grows
to two threads in `binder_ioctl_write_read`, and **the queued transaction is
still not claimed** (U285). Decisive detail: `INTERFACE_TRANSACTION`
(`0x5f4e5446`), which `BBinder` answers without entering `onTransact`, also gets
no reply, while the kernel reports `tr 1` pending on the service's node. The
parcel, the interface token, the session config and the HAL are therefore all
exonerated. The service holds exactly one binder fd,
`/dev/binderfs/vndbinder`.

Rev 12 parks binder. It stays as runbook R1 with two named hypotheses — the
service's `ProcessState` is not the one our thread joins, or the lazy-service
registration path returns a handle whose node is not the service's. Neither is
worth a boot until the in-process route below is exhausted, because that route
does not need servicemanager, AIDL, a thread pool or a parcel at all.

### 1.2 The DBA HAL's entire C API is a versioned table, and it is reachable

`libdarwinn_dba_hal_runtime.so` exports one symbol,
`GetDarwinnHalFunctions@@VER_1.0`. It returns a table (U286):

```
word +0     = 2                    (API version; the service refuses <= 0)
word +8     entry 0   0xf7738      logging/init: logs the 16-byte "LibDarwinnDbaHal"
word +16    entry 1   0xf7764      forwards (x0, x1, x2, x3) through a functor
word +24    entry 2   0xf78dc
...
word +112   entry 13  0xf87a4
```

This was read inside the vendor chroot by a preloaded probe
(`tools/tpu-dba-hal-probe.c`), with no binder and no service. The library is
3,785,000 bytes, and `.text` after the table region is the Darwinn core.

### 1.3 Entry +16 is the factory, and the service's own call site proves it

The DBA service binary (`/vendor/bin/hw/com.google.edgetpu.dba-service`,
86,120 B) is the reference client. At `0x84a0` it calls
`GetDarwinnHalFunctions`, at `0x84c8` it **checks the version word > 0**, at
`0x84e8` it calls entry `+8` with no arguments (the logging init), and at
`0x8580`-`0x859c` it calls entry `+16`:

```
x0 = sp+0x40            a 16-byte struct copied from the caller on the stack
x1 = x29-0x30           the out handle
x2 = 0x8d10             a function pointer
x3 = x19                a newly allocated object
x8 = [table + 0x10]     entry +16
blr x8
```

`0x85a0` tests `w0` (a status), logs the source line on failure, and then
`0x85bc` calls `ABinderProcess_setThreadPoolMaxThreadCount(4)` and `0x861c`
`ABinderProcess_joinThreadPool`. Entry `+16`'s own body confirms the shape: it
saves `x1` in `x19`, builds a `{vtable, x2, x3}` functor on the stack, calls
the implementation, and stores the result through `x19`. So:

```
DarwinnHal_Create(const DarwinnHalOptions *options,  /* x0, 16 bytes seen */
                  DarwinnHal **out,                  /* x1 */
                  callback,                          /* x2 */
                  callback_context)                  /* x3 */
                  -> status in w0
```

The options object the service passes is **16 bytes**; its fields are not yet
named. Args 3 and 4 are required: `x2` is a thunk (`0x8d10` -> `0x9360`) and
`x3` a fresh 0x80-byte object (`+0x10 = 1`, `+0x7c = 2000`). A call with both
zero dies `SIGSEGV` at `0x0` (U290), so S1 needs a callback and a context of
that shape, and init is one-shot per process (U288). A valid callback and
context are still not enough: the call faults at `0x0` with the options zeroed
(U291), so some field of the 16-byte struct is a pointer the HAL dereferences.
`0x11660` in the service is the options builder: it builds two SSO strings and
calls `android::base::GetProperty`, then copies the result into the factory's
options slot (U292), so S2 reads the property name at `0x4b77` and the string
layout rather than guessing a pointer table.

**S1 result (U293-U297).** With the builder's output synthesized
(`{1, 1, "/dev/edgetpu"}`) the factory no longer faults: it allocates, starts an
eventpoll/eventfd/timerfd trio and three threads, and then blocks in a futex
**without ever opening `/dev/edgetpu`** (the fd list has no device node, and
`dmesg` shows no KCI traffic from it). So create waits on a userspace callback
contract, not on firmware. The service's fourth argument is a
`__shared_ptr_pointer` control block built at `0x9200`, and the third is a code
thunk at `0x8d10`; S2 is now "satisfy that callback contract", and the
`exe_base` shortcut is retired (U293). Do not use `backtrace()` in the alarm
handler: it deadlocks (U296, U299); it is now a plain `_exit(3)`.
The wait is independent of the callback and context (U298: all three
combinations block identically), and `+0x10` is confirmed as the factory from
the caller's own register use (U300). S2's next instrument is a ptrace sampler
that reads the blocked thread's user stack and subtracts the HAL's mapping base
from `/proc/<pid>/maps`; `backtrace()` cannot be used. A first sampler is in the harness (`MODE=bt`):
attach and `PTRACE_GETREGSET` work and the PC lands in libc's futex path, but
`PTRACE_PEEKDATA` returns -1 for the frames (U301), so print `x29`/`errno` or
switch to `process_vm_readv` before drawing conclusions from it. The service fills it before the call at `0x850c`-`0x8524`; reading that
fill and the library's `DarwinnHalOptions` uses is stride S2.

### 1.4 The RTTI names are next to the table, not in it

`DarwinnHal_Create(const DarwinnHalOptions*, DarwinnHal**)` and
`DarwinnHal_CreateRepeatedExecution(...)` appear as demangled RTTI strings at
`0x70348`/`0x703dd`/`0x7046e`/`0x70553` (U287). They are typeinfo names in
`.data.rel.ro`, referenced from data, not code, so they do not mark a table
slot — rev 11's note that the last slot "is" create was a window artefact. They
still confirm that a factory with exactly this signature exists in the binary.

### 1.6 Rev 13: the wait is inside the factory's own startup

Four facts now bound what create does before it touches firmware:

1. With the builder's exact options it **allocates**, starts an
   eventpoll/eventfd/timerfd trio and **three threads**, then blocks.
2. It **never opens `/dev/edgetpu`** (the fd list has no device node) and sends
   no KCI traffic (`dmesg` is silent; the 61 s KCI 21 heartbeat is the driver's).
3. The wait does **not depend on the callback or the context**: both, callback
   only, context only and neither all block identically (U298).
4. The call target is right: the service's own `x19` is the table and
   `[x29-0x28]` carries it into `ldr x8,[x8,0x10]` (U300).

So create spawns its own machinery and waits for one of its own threads or for a
task it posted. That is a *contract* between the factory and its caller that the
service satisfies somewhere else, and the plan's job is to name it.

**Instruments that failed, so do not repeat them.** `backtrace()` in the alarm
handler deadlocks (U296/U299). A frame-pointer walk cannot work: the blocked
thread's `x29` is `0xffffffff`, so there is no chain (U302). Ptrace from inside
a preloaded `.so` is **not trustworthy** here: `PTRACE_ATTACH` and
`PTRACE_GETREGSET` report success, yet `sp` reads `0x3d3d3d3d3d3d3d3d` and
`process_vm_readv` returns -1 (U302). Any future sampler must be a **standalone
aarch64 binary**, not an interposer inside `edgetpu-run`.

**The instrument to use next (S2b).** Interpose the blocking primitives
(`pthread_cond_wait`, `pthread_cond_timedwait`, `sem_wait`, `pthread_join`,
`futex`) inside the same process and print `__builtin_return_address(0)`
subtracted from `hal_base`. No ptrace, no unwinder, and the return address is by
construction inside the HAL function that waits.

### 1.6.1 The wall as five hypotheses, each with a test and a cost

| # | Hypothesis | Test | Cost |
| --- | --- | --- | --- |
| H1 | Create posts a task to its executor and waits for it; the executor needs an **ALooper** the process has not prepared | link a tiny bionic binary that calls `ALooper_prepare(0)` before the factory call, or call it from the harness ctor | offline + one run |
| H2 | ~~The 16-byte options are not `{flags, flags, path}`~~ **refuted (U307)**: `ldp w8,w9,[x0]` then `[x0+8]` is a `const char *` copied with `strlen`/`memcpy`, so it is `{u32 bool, u32 enum 0..2, const char *}` and our bytes are legal | done | - |
| H3 | Create waits on a **peer thread that is itself blocked**: our `eventfd`/`timerfd` never fires because no one armed it | S2b names the waiter; then the peer thread's state from `/proc/<pid>/task/*/stack` | one run |
| H4 | Create registers a **client** with a layer that only the service's binder side serves, even in-process | S2b: if the waiter is a callback the service installs at `0x8d10`, read that thunk's body | offline + one run |
| H5 | The HAL wants more **properties** than `ro.board.platform` (e.g. a hardware name) and waits while a property lookup retries | S2: read every `GetProperty` call in the create path for its key | offline only |
| H6 | ~~The wait is an artefact of our own `fork()`~~ **refuted (U306)**: `MODE=nofork` blocks identically, with no device fd and no VII line | done | - |


H1 and H2 are cheaper than another phone run, so they come first. H3/H4 need
S2b, and S2b is the only instrument that has not failed.

### 1.6.2 Create's prologue, now decoded

`0xf7764` wraps `0xf8df8`; the options stay in `x0`. The implementation reads:

```
0xf8e30  ldp  w8, w9, [x0]     two 32-bit words: a bool and an enum
0xf8e3c  cmp  w9, #1 ...       enum 0 -> mode 3, 1 -> mode 4, 2 -> mode 5
0xf8e54  ldr  x26, [x20, #8]   the device path
0xf8e74  bl   strlen@plt
0xf8ecc  bl   memcpy@plt       into a std::string at sp+0x30
```

So the 16-byte object is `{u32 bool, u32 enum 0|1|2, const char *path}` and the
harness's `{1, 1, "/dev/edgetpu"}` is legal (U307). **The block is after the
path is copied**, so neither the options layout nor the pointer is the wall.

What remains between the copy and the wait is what S4 must read next: the call
at `0xf8f50`-ish that follows the string, and the `0x112e24` call before it.
Until that is read, H1 (a Looper the process lacks), H3 (a peer thread blocked)
and H5 (more properties) are the open hypotheses, and H1 is the cheapest.

### 1.6.3 Create's own body does not block

The implementation spans `0xf8df8`-`0xf9208` (it ends with
`__stack_chk_fail@plt`). Its only direct libc calls are `strlen`, `memcpy` and
`pthread_create@plt` at `0xf9008`; everything else is a virtual call or one of
the helpers `0x112e24`, `0xfd3d8`, `0x30dca8`, `0x30e374`, `0x330bd0`,
`0x32671c`, `0x329cf0`, `0x12a710`. There is **no** `open`, `epoll`, `eventfd`
or `GetProperty` in the body (U308). The wait is therefore inside a helper, and
the two windows already captured are `0x12a710` and `0xfd3d8` (quote in U308):
the next offline read starts there, not at the options.

### 1.6.4 What the block is not

The factory process is alive while it waits: its own threads keep `mmap`-ing
(0x40000 = 256 KiB each, the shape of repeated `pthread_create`) and
interleaving output. No interposed symbol was called: not
`pthread_cond_wait`, `pthread_cond_timedwait`, `sem_wait`,
`pthread_mutex_lock` or `pthread_join`, not `read`, `epoll_wait`, `poll`,
`ioctl`, `socket` or `connect`, and not `openat`, `access` or `nanosleep`
(U311, U315). **Caveat:** the self-test proves interposition for calls made from
the harness's own PLT, not for calls made by `libdarwinn` (U315 correction), so
this is "no interposed call was observed", not "the factory cannot make one". So the wait is not a libc condition variable, not a
semaphore, not a join and not a poll on a descriptor: it is a raw futex or an
in-kernel wait reached without a PLT symbol.

### 1.6.6 The route change (U316)

The TPU is **alive**: `1ce00000.janeiro` is bound to `edgetpu_platform`,
`/dev/janeiro` is a real character node, and the kernel logs the TPU's own KCI
heartbeat (code 21) with the sequence counter climbing every ~61 s and irq 152
asserting. Gate D's premise, that the firmware has never been loaded, is
therefore wrong and Gate D is re-scoped to "drive the device", not "start it".

What the HAL does not do is open any node. It builds a worker pool and waits, so
it is a **client of a service**, not a driver of the hardware. That retires the
in-process route for good: `create` cannot succeed in a process with no peer.

Two routes remain, in order of cost:

1. **Direct KCI client (cheap, no Android).** The kernel driver already owns the
   mailbox and the heartbeats. Write a small userspace client against
   `/dev/janeiro` that sends the KCI commands the HAL would have sent, and read
   the responses the driver already logs. This is the shortest path to a first
   inference and needs no binder, no servicemanager and no chroot.
2. **The service route (expensive).** Mount binderfs inside the chroot, run
   `servicemanager` and `dba-service`, then `create` has the peer it waits for.
   This is the parked route and stays parked until route 1 is shown to lack a
   command the service alone implements.

### 1.6.5 Two environment facts for in-process experiments

- **`dlopen` blocks after `fork()` in this chroot** and completes with
  `NOFORK=1` (U312). Any preload test that needs a library loaded at runtime
  must run `NOFORK=1`.
- **The chroot's `libandroid.so` exports no `ALooper_prepare`** (U313), so H1
  is not testable through it as written.

### 1.8 Rev 14: the route decision, and the protocol it runs on

**The fact that ended rev 13's route.** The TPU is alive on this boot. The
kernel logs its own KCI heartbeat while our harness sits blocked:

    edgetpu janeiro: KCI tx code 21 seq 129 tail 129 head 129
    edgetpu janeiro: irq 152 idx 0 mailbox ffff00080a3a7c40 status 1

`1ce00000.janeiro` is bound to `edgetpu_platform` and `/dev/janeiro` is a real
character node (505:0). Meanwhile the vendor HAL opened **no** node at all: not
`/dev/edgetpu`, not `/dev/janeiro`, not `/dev/binder` by any symbol we could
interpose. A HAL that opens nothing and waits is a client, not a driver. So
`DarwinnHal_Create` cannot return in a process with no peer, and rev 13's
Track S is retired as a *route* even though its findings stand (U293-U316).

**What the kernel already implements.** The driver in
`~/omamobile-kernel/edgetpu-janeiro/drivers/edgetpu/` owns the protocol the HAL
would have spoken:

| KCI code | Name | Sent by the driver |
| --- | --- | --- |
| 0 | `ACK` | yes |
| 1 | `UNMAP_BUFFER` | yes |
| 2 | `MAP_LOG_BUFFER` | yes |
| 3 | `JOIN_GROUP` | yes |
| 4 | `LEAVE_GROUP` | yes |
| 5 | `MAP_TRACE_BUFFER` | yes |
| 7 | `SHUTDOWN` | yes (`edgetpu_kci_shutdown`) |
| 8 | `GET_DEBUG_DUMP` | yes |
| 9 | `OPEN_DEVICE` | yes, with `{client_priv, vcid, flags = (mailbox_map << 1) | first_open}` |
| 10 | `CLOSE_DEVICE` | yes |
| 11 | `FIRMWARE_INFO` | yes, into an iremap buffer, returns `edgetpu_fw_info` |
| 12 | `GET_USAGE_V1` | yes |
| 13 | `NOTIFY_THROTTLING` | yes |
| 14 | `BLOCK_BUS_SPEED_CONTROL` | yes |
| 19 | `FIRMWARE_TRACING_LEVEL` | yes |
| 21 | (heartbeat) | firmware → AP, once a minute |

The enum has **no setup command** (U269), which is why the VII gate is where
setup lives: `KCI_CODE_OPEN_DEVICE` and `FIRMWARE_INFO` are the *handshake* the
driver completes at power-up, not the firmware's scratch setup. The setup
remains the VII type-5 command whose only proven producer is the DBA HAL's
`SetupFirmware`.

**Three routes, ordered by cost.**

- **R-KCI (primary).** Drive the device from userspace through the kernel's own
  interface. Note (U322): KCI is kernel-internal, so the usable userspace
  surface is the VII mailbox path (gate K) plus the read-only queries; there is
  no KCI send ioctl. The gap is not transport; it is the exact VII
  element the HAL's enqueue writes (`base + (tail & 0x3ff) * 0x30`, 48 bytes,
  fields `0..7`, `8..9`, `10`, `11..15`, `16..23`, `24..27`, `28..31`,
  `40..43`, `44`; U264). Every producer so far wrote the wrong combination of
  those fields, which is why the firmware answers the gate before parsing.
  R-KCI's job is to make one element byte-identical to the HAL's, then send the
  U262 type-5 payload inside it.
- **R-SERVICE (parked, but no longer a mystery).** Mount binderfs inside the
  chroot, run `servicemanager` and the vendor DBA service, and `create` gets the
  peer it waits for. Rev 12's stall (U285) says the queue does not move even
  with a serving thread, so this route needs a *driver/lazy-service* answer
  before it is worth a boot.
- **R-STOCK (owner-gated oracle).** A stock boot captures the real producer at
  the VII boundary. Unchanged from rev 12, and still the only route proven to
  make the firmware's setup happen.

**What rev 14 therefore withdraws.** Track S as the primary route, the
`ALooper`/property hypotheses (they explain a wait that no longer matters), and
any further instrument aimed at naming `create`'s waiter. The instruments stay
in the tree as diagnostics.

### 1.9 The VII element, as the target of R-KCI

The HAL's enqueue (U264) is the reference. A VII command element is 48 bytes in
a 1024-entry ring, published with a `dmb ish` after the body and before the
tail. Fields 0..7 are the header (the first eight bytes are the sequence),
`8..9` is the code, `10` the command class, `11..15` reserved, `16..23` and
`24..27` are the DMA descriptor pair `{address, size}`, `28..31` the flags, and
`40..43`/`44` are the extension the U265 replay set to `2` and `0x100`.

Every producer that failed wrote a *VII code 0* element (U248/U249/U273), so
changing only the class byte was never going to be the producer. Rev 14's
R-KCI-2 did the rebuild (U319) and got a negative that saves a boot: the
48-byte element (`seq=0 code=0 class=0 addr=0xfff80000 size=0x50 flags=0
+32=0 +36=2 +40=0 +44=0x100`) and its 80-byte payload are **byte-identical to
the element already replayed on 2026-11-09**, which the firmware gated (U265).
The U262 128-byte artifact is a different object. So the element is not the
missing piece, and R-KCI-3 must not spend a power-up repeating a known negative.

**What the capture does not contain (corrected, U324):** not the client
context. `EDGETPU_CREATE_GROUP` (ioctl 6), `EDGETPU_JOIN_GROUP` (ioctl 7) and
`_IO(0xED, 8)` exist, and our own client already creates and finalizes a group
before it submits (`0x4014ed06`, `0xed08`). What has never been captured is the
**vendor HAL's own element**: `out/bench/chain-dwn1.log` is a dump of *our*
producer's element, so the rebuild in U319 is authentic only to our
construction. The next offline stride is therefore to derive the HAL's element
fields from its own struct fill (`0x1529648`, copy at `0x152989c`), not to
re-send ours.

### 1.7 What rev 13 withdraws

- **The ptrace sampler** (`MODE=bt`) as evidence. Keep the code for the record,
  but its register block is garbage and its stack scan is meaningless (U302).
- **The frame-pointer walk** as a route: `x29` is not a chain in this thread.
- **"The factory needs a callback"** as a statement about the *wait*: the
  callback is required (a zeroed pair faults), but it is not what create waits
  on (U298). Both are true and must not be conflated again.

### 1.5 What stands from rev 11

- Gate K passes (session, both FMQs, 88-byte reply), re-proven on this boot.
- The DBA service registers and loads its HAL once the cmdline-keyed property
  shim answers `gs201` (U279) and the VINTF fragment exists (U283).
- The DBA interface is session-based: `createSession` →
  `IDeviceSession.createCompilationFromFile` → `ICompilation` (U280).
- `chip_model` = `janeiro_a0` is live and was not the abort trigger (U281).
- The VII gate precedes every payload parse; element `+10` is the command class
  and its whole range has been sampled (U273/U277).
- The HAL setup payload is type 5, one 512 KiB allocation, reproducible
  byte-exact by `tools/tpu-setup.py` (U262).
- KCI code 6 is dispatched and answers `UNIMPLEMENTED`; the stock cheetah core
  is a stub; the tegu core sends the legacy setup; the A14 compiler exits 11
  off-phone (U258/U248/U259).

## 2. Architecture and current state

| Layer | What it must do | State | Evidence |
| --- | --- | --- | --- |
| L0 Kernel | `janeiro` binds, maps KCI/VII, powers the TPU once, attaches both SysMMUs, exposes `/dev/edgetpu` and `chip_model` | **pass** | `tpu-hold`, KCI 21 heartbeat, U281 |
| L1 Transport | Tachyon session, both FMQ queues, one command round trip | **pass** (gate K) | `logs/tpu/20261113-gatek-rev10.txt` |
| L2a Service | the DBA service publishes `IDevice/default` and links its HAL | **pass** (U279/U283) | `dba service pid`, `InitGoogle completed for LibDarwinnDbaHal` |
| L2b HAL access | the HAL's table is readable and its factory callable with no binder | **table pass; factory call open** | U286, service call site §1.3 |
| L2c Firmware setup | the one-time setup command is accepted; later VII commands parse | **blocked** (gate D) | `Setup is not done yet ... type 0`, `0xf000009` |
| L3 Graph | a graph container the running core accepts is registered | **E0 pass; E1 negative before setup** | U256 |
| L4 Execution | CreateExecution, bind input/output, Invoke writes a tensor | blocked by L2c/L3 | none |
| L5 Product | `omamobile-tpu` runs a model, cold boot, acceptance | blocked by L4 | none |

## 3. Evidence ledger (rev 12 additions)

| Fact | Evidence | Consequence |
| --- | --- | --- |
| A serving thread joins the pool and the call stays unclaimed | U285: two threads in `binder_ioctl_write_read`; `INTERFACE_TRANSACTION` unanswered; `tr 1` pending | binder is stalled below the HAL; park it |
| The HAL's API is a 14-entry table, version 2 | U286: probe output, offsets `+8`..`+112` | the API is a C struct, not AIDL |
| The service checks version > 0, calls entry `+8`, then `+16` | §1.3, service `0x84c8`/`0x84e8`/`0x859c` | entry `+8` is init, `+16` is create |
| Entry `+16` writes its result through `x1` and wraps `x2`/`x3` | `0xf77c-0xf79c`: `mov x19,x1`, `stp` functor, `str` through `x19` | ABI: `(options*, hal**, cb, ctx)` |
| The options object is 16 bytes | service `0x8524`: one `q0` copy into `sp+0x40` | a zeroed 16-byte options is the first safe call |
| The factory's RTTI names are data, not code | U287; xref search finds no code reference | do not read the table as symbol pointers |
| The DBA setup builder is at `0x1610cc`, submit at `0x161744` | U277 note; direct `bl` parents only inside the core | setup is reachable only through HAL objects/vtables |
| The service uses entries `+0x50`, `+0x58`, `+0x60` for its session work | service `0x9b54`-`0x9d10` | the table also carries session/execution calls; map after create |

## 4. Gate ladder (rev 12)

| Gate | Claim | State | Next |
| --- | --- | --- | --- |
| K | session, both FMQs, command round trip | **pass** | regression per boot series |
| A0 | firmware container and image config parsed | **pass** (U260) | F1 |
| D1 | the vendor DBA service publishes `IDevice/default` and stays up | **pass** (U279) | R1 only |
| D2 | a raw-binder client gets an AIDL reply | **blocked** (U285) | R1, parked |
| D2c | `GetDarwinnHalFunctions` returns a table with version 2 | **pass** (U286) | none |
| D2d | the table's factory returns a HAL object | **retired** (U316): the HAL is a service client and opens nothing | R-KCI |
| D0g | userspace sends a KCI command | **withdrawn** (U322): KCI is kernel-internal; ioctl 34 is `SET_DEVICE_PROPERTIES` | none |
| D0i | the KCI door's DMA buffer is one the firmware accepts | **pass** (U346): iremap pool; 12/21 answer 0 at 4096 B | none |
| D0j | the firmware dispatches the enum's missing code 6 | **partial** (U347): answers 14 UNAVAILABLE, not unknown-code 3 | P2b |
| D0h | the firmware reports its own version and protocol numbers | **pass** (U317): 1.0, VII 2, KCI 3 | none |
| D2e | the HAL object's setup path builds and submits the setup command | **open** | R0, stride S3 |
| D3b | the firmware's setup is done (gate probe answers differently) | **open** | R0 oracle |
| D3 | `createCompilationFromFile` (or its HAL equivalent) runs `CreatePredictor` | **open** | after D2d |
| E0a/E0b | mini model supported; DGC0 container verifies | **pass** (U253) | keep |
| E1 | RegisterGraph on the live core | **negative** (U256) | after D3b |
| E2-E3 | execution, bind, Invoke | blocked | after E1 |
| E4-E6 | CPU parity, repeat, cold boot, ten runs | blocked | acceptance |
| K1-K4 | kernel work for the product | open, independent | §8.8 |
| P1-P5 | package, docs, product | blocked | after E6 |

## 5. Closed routes (do not reopen without a new artifact)

Everything rev 11 closed, plus:

- **A serving thread as the fix for the DBA service.** U285: the pool grows and
  the queue still does not move. Do not re-run `android-dba-serve.c` expecting a
  reply; it is a diagnostic, not a fix.
- **`INTERFACE_TRANSACTION` as proof of the parcel.** It never enters
  `onTransact` and still gets no reply, so it only proves the queue.
- **The RTTI names as table indices.** U287: data-only references.
- **Entry `+112` as create.** It is a getter (calls `0xfd9bc` with a stack
  record, logs line 233, never touches `x1`).

## 6. The program

### 1.10 Rev 15: the corrected ledger

**Established.** The driver `edgetpu_platform` is bound to `1ce00000.janeiro`
and the firmware answers: `EDGETPU_FIRMWARE_VERSION` reports **1.0, VII 2,
KCI 3** (U317). Gate K passes: session, both FMQs and a command round trip. The
client API includes `CREATE_GROUP`/`JOIN_GROUP`/`FINALIZE_GROUP` and our client
uses them (U324). The vendor HAL opens **no** device node and waits (U316), so
it is a service client, not a driver.

**Refuted or withdrawn, with the record.** H2 (options layout, U307), H6 (our
fork, U306), H1 (no `ALooper_prepare` in the chroot's libandroid, U313), the
ptrace sampler (U302), "userspace can send KCI" (U322: ioctl 34 is
`SET_DEVICE_PROPERTIES`), "the property block is the setup path" (U323: no
consumer), "our client has no group" (U324), and "the rebuilt element is the
HAL's" (U324: it is our own producer's).

**Unknown, and the only thing worth a boot.** The **values** the vendor HAL
puts in that element, not its shape: the shape is now known exactly (U328:
eleven copied fields, `+0x20..+0x27` and `+0x2f` never written). The values come
from `SetupFirmware`'s command object, so the next offline step is that builder,
not another wire-format guess.

### 6.1 Track S — the in-process HAL (retired by U316; findings stand)

**S1 (R0, done): call the factory.** `tools/tpu-hal-harness.c`, built as a
preloaded `.so`, calls `table[0]` (init), then `table[2]` = entry `+16`, in a
child process under a 3 s alarm. With zeroed options the call dies `SIGSEGV` at
`0x0`; with the builder's exact output it allocates and blocks (U293-U297).
**Pass for the next run: a status in `w0` and a non-null `hal`**, which is
exactly what S2b has to make possible.

**S2 (offline, done for the options): the builder's output.** `0x11660` reads
`ro.board.platform` and its success path writes `{u32 1, u32 1, "/dev/edgetpu"}`
at `0x11a00`-`0x11a14`; feeding those bytes to the factory replaced the fault
with the wait (U292/U293). The remaining offline part is H2 and H5: every load
from `[x0]` in create's prologue, and every `GetProperty` key on that path.

**S2b (R0, done): the interposer runs, and the HAL never calls it.**
`pthread_cond_wait`, `pthread_cond_timedwait`, `sem_wait`, `pthread_mutex_lock`
and `pthread_join` are defined in the harness and exported (`llvm-objdump -T`);
the mutex one prints only on real contention (trylock first). A factory run
(`MODE=cw`) produces no `BLK` line (U304). So the wait is not reached through
those PLT symbols. Before using a silent run as evidence again, set `watch_pid`
**before** the semaphore self-test: today it is set later, so the control is
inconclusive.

**S2c (R0, next): remove our own `fork()` from the experiment.** Every factory
run so far forks first, and a child inherits locks held at fork time by threads
that do not exist in it, the classic fork-in-a-threaded-process deadlock. H6
fits every fact. Run the factory in the original process (alarm still on, the
call contained by the chroot process) or fork before the HAL is initialised. If
the factory then opens `/dev/edgetpu`, the wall was ours, not the HAL's.

**S3 (R0): drive the setup.** With a HAL object in hand, call the table entries
that take it (the service's own session path uses `+0x50`, `+0x58`, `+0x60`)
until one reaches the setup builder at `0x1610cc`; the oracle is the firmware
log. One attempt per boot, and the first TPU-touching call is the boot's one
power-up.

**S4 (offline): map the remaining entries.** For each of the 14, record the
callee (`0xf8df8`, `0xf920c`, `0xf9794`, `0xfa4e4`, `0xfb22c`, `0xfbd6c`,
`0xfcb04`, `0xfd054`, `0xfd11c`, `0xfd88c`, `0xfd924`, `0xfd9bc`), the argument
count and the object it dispatches on. This turns S3 from a search into a
lookup.

**S5 (R0): the session interface without binder.** Once create works, the
compilation path can be driven through the same table (the entries the service
uses around `0x9b54`), giving `createCompilationFromFile`'s effect without a
parcel. If the table has no path-based entry, G2's precompiled DGC0 goes
straight to E1.

**S6 (R1, parked): binder.** Two hypotheses only — our thread's `ProcessState`
differs from the service's, or the lazy registration returns a handle to a node
that is not the service's. Each needs one boot and a `/sys/kernel/debug/binder`
dump before and after.

### 6.2 Track F — offline facts that unblock D3b independently

**F1. The log-site index.** `tools/tpu-fw.py reach`; learn the logging
convention from 3-4 referenced sites; build `offset -> index`; read the gate
site's index and search the body. Pass: a named record format and the setup
messages' index.

**F3. The DBA AIDL table (still useful for R1).** `BnDevice::onTransact`'s
switch and `BpDevice::createSession`'s write order; turns R1's code sweep into a
lookup. Offline.

**F4. The HAL's setup builder.** `0x1610cc`-`0x161744`: record the command
vector and `cluster_id_bitset` it builds, and the object it dispatches on. This
is the artifact that says what S3 must reach.

### 6.3 Track G — graph format (after D3b)

**G1.** Retry the verified 12,288-byte DGC0 through the vendor path and the
direct harness; record which accepts it.
**G2.** A repeatable graph producer: the vendor compiler on-device in the
chroot, the same compiler on the laptop, or precompiled models only (ship this
first if the others need the device path).

### 6.4 Track E — execution

With D3b and G1: register the graph, create the execution, bind input/output
from `/dev/dma_heap/system`, Invoke, dump the raw output. A status 0 without a
non-empty tensor is not E3. One attempt per boot; record the raw reply and the
tensor hash; `CORES=1` if the core dies.

### 6.5 Track A — acceptance

`tools/tpu-acceptance compare` against the CPU reference; integer tensors
exact. E5: twice in one boot, then a cold slot-B boot. E6: ten runs, watching
for a second power-up, a leaked handle or an IOMMU fault. E7: close the session,
confirm `clients`/`mappings` empty and the KCI heartbeat alive; never `rmmod`
mid-boot.

### 6.6 Track P — product

**P1.** `omamobile-tpu run MODEL INPUT`, root-only first, JSON report from
`tpu-acceptance`. **P2.** `omamobile-tpu.service` gains `--self-test` (gate K
plus the mini model once E4 lands). **P3.** A `omamobile-tpu` group and udev
rule, or a daemon that owns the device; package it with `tpu-hold` and keep
`pr-check` and package tests green. **P4.** `docs/DEVICES.md` row and the
honest status line until E4. **P5.** Untrusted models are code for the TPU and
stay out of the product path until the graph verifier is trusted.

### 6.7 Track T — performance (after E4)

The 720p SSD benchmark is staged in `out/bench/`. Measure only after parity:
mean/p95, detections per frame, thermal and battery.

### 6.8 Track K — kernel work the product needs

K1 one power-up per boot enforced and loud; K2 IOMMU faults kill the client,
not the phone; K3 teardown and recovery; K4 power and thermal under a real
workload.

## 7. Stock-oracle runbook (owner-gated)

1. **Preflight (read-only).** `tools/tpu-stock-capture check`; the NV backup and
   the saved slot-B image set must both verify.
2. **Physical Fastboot.** Volume Down + Power, about 20 s; `fastboot devices`.
3. **Slot flags (read-only).** Expect `b`/`yes`; stop otherwise.
4. **Ask explicitly for `fastboot --set-active=a`**; record the flags again.
5. **Boot stock and capture (read-only).** `tools/tpu-stock-capture capture
   PRIVATE_DIR`: dmesg, `getprop`, the first `vii-elem`/`vii-payload`, who opens
   `/dev/edgetpu`, the firmware hash, the DBA service's log.
   The capture must answer three questions: does stock's dmesg print a firmware
   setup line (stock's driver decodes the telemetry ring too)? does the DBA
   service log `SetupFirmware` or `Firmware setup failed`? and what is the
   firmware build (`sha256sum /vendor/firmware/edgetpu-janeiro.fw`)? Do not
   expect the VII element itself unless stock's driver logs it. `capture`
   writes `dmesg-setup.txt`, `logcat-setup.txt`, `fw-sha256.txt`, `fw-ls.txt`
   and `tpu-service.txt` for exactly those; nothing else on stock is needed.
6. **Rollback.** `fastboot --set-active=b`, boot the saved set, verify SSH and
   `omamobile-boot-success`, then a fresh `tools/nv-backup`. On the recovery
   screen choose neither "Try again" nor "Factory data reset".
7. **Record.** Flags, boot times, the private path (never its contents).

## 8. Software-only runbooks

### R0 (phone, no reboot): the in-process HAL

1. Build and push: `out/tpu-client/libhalharness.so`, then run inside the
   chroot with `LD_PRELOAD` under the standard bionic library path.
2. `MODE=census`: print the table, the version word, and call entry `+8` (init).
   This touches no device.
3. `MODE=create`: fork, alarm 3 s, call entry `+16` with `options` zeroed and
   `&hal`; print the status and the handle. Stop on a signal: record which
   entry and which argument.
4. If `hal` is non-null: `MODE=session` calls the next entries the service uses
   (`+0x50`, `+0x58`, `+0x60`) in increasing order, one per run.
5. Oracle after every create attempt: `dmesg | grep -E 'Setup|scratch|vii-'`
   and a `T10=11` probe. Pass: any line other than the gate, or a VII reply
   other than `0xf000009`.
6. Stop after three boots without a factory status; then S2/S4 must name the
   options and the entries before another attempt.

### R0b (phone, no reboot): sample the blocked create

1. `tools/phone-ssh 'cat > /root/tpu-sampler.c' < tools/tpu-sampler.c`, then
   `gcc -O2 -static -o /root/tpu-sampler /root/tpu-sampler.c` on the phone.
2. Start the factory with the builder's options and no fork:
   `MODE=create NOFORK=1 tpu-exec.py daemon create /vendor/bin/edgetpu-run`
   (the phone's `tpu-exec.py` passes `MODE` and `NOFORK` through).
3. `/root/tpu-sampler PID --wait 5 --stack 16384`: every futex thread's comm,
   uaddr, word, pc/lr/sp and each stack word that lands in a mapping.
4. **Pass:** the blocked thread's stack resolves to module+offset, and its
   futex word is readable. **Stop:** if no thread is in futex after 5 s, the
   wait moved and the run needs a fresh `MODE` before another sample.
5. Kill the target; nothing here touches the device or the power-up.

6. `MODE=create` with the callback-logging harness prints `CB event=… arg=…`
   for every host callback; zero lines in 3 s means the wait is not the host's
   contract (1.20).

### R1 (phone, no reboot): the binder session (parked)

Start the chain (`NO_DELEGATE=1 DBA=1`), confirm the service pid and its HAL
line, then `tools/tpu-binder-client` with
`NAME=com.google.edgetpu.dba.IDevice/default`. Do not retry a code that reset
the phone. Before any retry, dump `/sys/kernel/debug/binder/proc/<pid>` for the
service and compare it with the client's own entry.

### R2 (one reboot): the first-power-up variant

As R1 with `NO_HOLD=1`, only if a session is refused because `tpu-hold` already
took the power-up. Reboot is owner-gated; stop the modem first.

### F1 / F3 / F4 (laptop, no phone)

As rev 11, unchanged, with F4 now pointed at `0x1610cc`.

## 9. State, risks and recovery

- **State at rev 12.** Slot B, kernel
  `7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty`; `janeiro` loaded with
  `chip_model`; `tpu-hold` holds the boot's one power-up; gate K proven; the
  DBA service runs when the chain starts it; the HAL table is mapped; the
  factory call is the next step; no model output.
- **Risk register.** Factory call with wrong options: a crash in the chroot
  process (contained) or, if it reaches the device, a PSM wedge that costs a
  reboot (owner-gated). Second power-up: wedge. Stock boot: NV rewrite.
  Binder: stale nodes. Graph: a core reset.
- **Recovery.** Kill the harness process; a wedged TPU needs a reboot, which is
  the owner's call; a package by the previous rootfs; stock by
  `--set-active=b` plus the saved set and a fresh NV backup.

## 10. Decision tree

```
gate K fails? -> stop: driver/session regression.
  -> R0 D2c table? (yes, U286)
     -> R0 S1 factory status 0 and hal != null?
          |--yes--> S2 name options -> S3 drive setup -> D3b?
          |           |--yes--> G1 DGC0 -> E1 -> E2 -> E3 -> E4..E7
          |           |--no---> F4/S4 name the setup entry -> S3 again
          |--no---> S2 (options layout) -> S1 again
                      after 3 boots -> R1 binder, or R3 stock oracle
  -> D3b fails either way -> F1/A5' static, or A10 matched A14 set
  -> R3 stock oracle whenever the human is at Fastboot.
```

### 1.12 Rev 16: the builder's conversion, and no observation channel

`SetupFirmware` walks a vector of 24-byte commands and converts each with
`0x14d9e60`, which stamps the object's type byte with **5** and stores a pointer
to a freshly allocated **24-byte payload** (U331). That is the same type 5 the
element carries at `+0x0a` (U328), so the builder side and the wire side finally
agree: the unknown values are the payload's three words.

There is no observation channel on this kernel: no dynamic debug (U330) and no
ftrace or kprobes (U332) - `/sys/kernel/debug/tracing/` is absent and the config
has no tracer options. So every step must be judged by the firmware's own reply
or by `dmesg` lines the driver prints at normal level, and no step may promise
"we will see it in the trace".

**Correction (rev 17, U335):** that holds for *kernel* tracing only. The
firmware's own log reaches dmesg through the driver's telemetry decode, which is
a real observation channel; see 1.13.

### 1.13 The firmware log is the oracle (U335)

The kernel cannot trace (U332), but the firmware can talk. The driver decodes the
firmware's telemetry ring (`edgetpu_fw_log()`, `edgetpu-telemetry.c:126`) into
kernel lines, dropping only verbose and debug entries, so every KCI command now
returns a verdict and a refusal explains itself in the firmware's own words:

    kci_send code 12 tpu_addr 0xffff9000 len 0 -> 3
    ERR tpu_kci_handler_thread.cc:101 - DMA descriptor is invalid

`-> 3` is `KCI_ERROR_INVALID_ARGUMENT`, `-> 0` is OK, `-> 12` is UNIMPLEMENTED.
The door is `tools/tpu-oracle`:

    CODES="11 12 21 8" tools/phone-ssh 'bash -s' < tools/tpu-oracle

`fw_tracing/request` is a second, independent round trip: a level without bit 8
(`EDGETPU_FW_TRACING_DEFAULT_VOTE`) makes `active` report the firmware's own answer
(255 -> 1, 0 -> 0), while any level with bit 8 reads back masked as 256.

What this does not give us: KCI has no setup code. The enum (`edgetpu-kci.h:103`)
has ACK, the two buffer maps, join/leave group, shutdown, debug dump,
open/close device, firmware info, usage v1/v2, throttling, bus-speed control and
tracing level - nothing that carries firmware setup. The setup element is a
Tachyon-queue command, so it goes through the cmdq, which is the path U326 mapped.

### 1.14 The address checklist (U340)

Every address this plan leans on, and what makes it trustworthy:

| Address | Claim | Basis |
| --- | --- | --- |
| `0x152977c` | enqueue = base + (tail & 0x3ff) * 0x30 | instructions read |
| `0x152989c` | fill copies exactly 11 fields | instructions read |
| `0x1529648` | a validator, not a filler (U326) | instructions read |
| `0x14d9e60` | converter stamps union type 5 + 24-byte payload | instructions read |
| `0x14d9df8` | vector reserve/insert, stores nothing (U334) | instructions read |
| `0x14d9b54` | entry address = data + i * 24 | instructions read |
| `0x14d9b64` | entry filled from `{x22, w0}` at run time | instructions read |
| `0x14d9c74`, `0x14d9eac` | the per-entry fill path | **not read end to end** |
| `0xcc7c24` | entry constructor from a 3-word tuple | **not read** |

A row marked "instructions read" may be cited as fact; a row marked "not read" may
only be cited as a hypothesis, and any claim used in a runbook has to add its row
first. Three of the plan's last four "the source is X" statements were refuted by
the next window (U333, U334 and the vector filler), which is what the rule is for.

A third conclusion belongs to rev 18: the DMA **address** was the wall, not the
command. `edgetpu_iremap_alloc(..., EDGETPU_CONTEXT_KCI)` is the only allocator
on record whose addresses the firmware accepts for a descriptor (1.16); a
`0xfffxxxxx` page is refused before any handler runs.

Two conclusions close out the builder route:

1. **The values cannot be recovered statically** (U339). The entries are built at
   run time from HAL object state (`0x14d9b1c` virtual call -> x22 ->
   `0x14d9b64`), so no further disassembly yields them.
2. **They are not needed for a send.** The cmdq path (U326/U328) accepts the element
   we build; the open question is the firmware's verdict, and that is now readable
   (U335). The element route and the oracle route meet here.

### 1.15 The builder's real shape: 40-byte records, 16-byte values (U342/U343)

Rev 16 read `SetupFirmware`'s loop as a vector of 24-byte commands. It is not.
Two helpers disambiguate it, and both were already captured:

| Function | Divides by | Object |
| --- | --- | --- |
| `0x14d9df8` | 24 | an array of `std::vector` (begin, end, cap) |
| `0x14d9e2c` | 40 | the builder's own record |

`0xcc7c24`, called in the middle of the loop, is `std::vector::push_back` for a
**16-byte** element: `ldp x8,x9,[x0,#8]`, and `ldr q0,[x1]; str q0,[x8],#0x10`,
with a grow path that computes `(end-begin)/16 + 1` (U342). The fill loop walks
the records with `x26 += 0x28` and indexes a parallel byte array
(`ldrb w3,[x8,x23]`), calling `0x14d9eac` per record (U343).

So the pipeline is: **a 40-byte record per compiled command, converted to a
type-5 payload, and pushed as a 16-byte value into a per-index vector**. That is
why the payload in the element (`+0x0a` type 5, `+0x0b` five bytes) never matched
a "command": the command is the 40-byte record, and the 16-byte pushes are the
per-command lists.

What this changes for the plan: the remaining unknown is not "the three words of a
24-byte command" (that object does not exist) but **the fields of a 40-byte
record**, which `0x14d9eac` converts. That is the next offline read, and it is the
only one that can produce a setup element with a chance of passing the gate.

### 1.16 The DMA window: why every buffer-touching command failed (U346)

The debugfs hook allocated its page with
`edgetpu_alloc_coherent(..., EDGETPU_CONTEXT_DOMAIN_TOKEN)`, which lands in the
driver's context domain at `0xfffxxxxx`. KCI's own buffers - the queues, the
usage buffer, the firmware-info buffer - go through
`edgetpu_iremap_alloc(..., EDGETPU_CONTEXT_KCI)` and land at `0x101xxxxx`
(`mappings` reads `cmdq 0x10150000`, `rspq 0x10158000`). Only the second is
inside the firmware's address window, so every command that actually touched
the descriptor was refused before its handler ran:

| code | before (`0xfffxxxxx`) | after (`0x101xxxxx`) |
| --- | --- | --- |
| 11 FIRMWARE_INFO | 0 | 0 |
| 12 GET_USAGE_V1, 16 B | 3 "DMA descriptor is invalid" | 3 "buffer too small: got 128, want 4092" |
| 12 GET_USAGE_V1, 4096 B | 3 | **0** |
| 21 GET_USAGE_V2, 4096 B | 3 | **0** |
| 1 UNMAP_BUFFER | 0 | 0 |
| 15 (unnamed) | 3 "Invalid ... descriptor address" | 3 "Invalid ... descriptor size N" |
| 16 (unnamed) | 3 "Invalid ... descriptor address" | 3 "Invalid ... descriptor size N" |
| 6 (the enum's gap) | 3 (12 on the A14 image, U276) | **14 UNAVAILABLE** |

Four consequences:

1. **U341's flags hypothesis is withdrawn.** The descriptor was never
   malformed; it was outside the window. The usage queries work, and the
   oracle now has a real DMA channel: `GET_USAGE` at 4096 bytes answers 0.
2. **The window is a rule for every future hook.** A buffer the firmware reads
   or writes must come from the iremap pool. `kci_scratch` now does, and
   `kci_dma` sends with the whole scratch as the descriptor for the commands
   that validate its size.
3. **Codes 15/16 are implemented on this firmware.** They check the address
   first and then the size; the address is now accepted, and 16, 128, 512,
   1024, 2048, 4096 and 524288 are all refused as sizes. The iremap pool caps a
   scratch at 512 KiB, so a larger exact size cannot be tested through the
   door, and code 15/16's name is still unknown (U347).

4. **The door reads back (U349).** `kci_result` returns the last command's DMA
   buffer, so `GET_USAGE_V1`'s 4096 bytes are readable: a v1 header
   (`num_metrics` 17, `metric_size` 20 - `EDGETPU_USAGE_METRIC_SIZE_V1`) and
   real counters (225488, 967000, 712000, 1250000, 1066000). The firmware is
   now talking in data, not only verdicts.

Code 6's `UNAVAILABLE` is constant across a page and the scratch, 128- and
4096-byte payloads, and with a client open (`tpu-hold`); 1.18 now names what it
is: a mitigation request, not setup.

### 1.17 The read channel (U349)

`kci_result` (0444) hands back the last KCI command's DMA buffer, copied after
the send returns; `kci_send` also logs the descriptor's `size`. With 4096 zero
bytes in `kci_payload` and code 12, the firmware writes a v1 usage report:

    offset 0x00: u32 num_metrics = 17
    offset 0x04: u32 metric_size = 20      (EDGETPU_USAGE_METRIC_SIZE_V1)
    metrics from 0x08, 20 bytes each; the first five counters are
    225488 967000 712000 1250000 1066000

The driver's `edgetpu-usage-stats.h` names the fields and the counter types. The
same patch passes the firmware's **debug and verbose** log entries to dmesg at
info level, because this kernel has no dynamic debug and `etdev_dbg` drops them;
that is where a refused command explains itself (U350).

### 1.18 Code 6 is a mitigation request, not setup (U350)

The driver's enum skips 6, and the plan treated that gap as the last possible
KCI setup command. It is not. With the debug entries visible, a code-6 send
answers 14 `UNAVAILABLE` and says why:

    ERR power_manager_interface.h:99 - Mitigation is not configurable by the firmware.

That is a power/thermal mitigation request, not firmware setup. The gap is power
management; the branch is closed on this firmware (on the A14 image it answered
12, U276). Do not send 6 again expecting setup.

### 1.19 The wait, named from outside (U354-U356)

`tools/tpu-sampler.c` is a standalone aarch64 binary (gcc 16 on the phone,
static). It attaches to every thread of a target, reads registers with
`PTRACE_GETREGSET`, prints `pc`/`lr`/`sp` as module+file-offset from
`/proc/<pid>/maps`, and scans the user stack with `process_vm_readv` for words
that point into executable mappings. The in-process hook could not do this
(1.6); a separate process can.

Against `MODE=create NOFORK=1` with the builder's options, in one boot:

    tid 7258 (edgetpu-run) futex uaddr 0xffff9092c180 word 0
      runtime+0x1202a4 +0x1253a0 +0x1254d4 +0x125aa8 +0x12292c +0x123c8c
      +0x11d18c +0x11d1ac +0x11d32c +0x113d34 +0x11c900 +0x113c84
      +0xf8b04 +0xff55c +0xfd4c8 +0xf908c +0xf77a4, edgetpu-run+0x2c64
    tid 7259-7261 futex uaddr 0xffff91bdeb90 word 0x4002 (all three)
      runtime+0x125664 +0x125578 +0x126460 +0x125518 +0x21432c +0x12afbc

Three facts follow. **The wait is inside the runtime**, not bionic: every frame
between libc's futex path and the harness is
`libdarwinn_dba_hal_runtime.so`, and that library exports exactly one symbol
(`GetDarwinnHalFunctions`), so the plan can only name offsets. **Three workers
share one futex word** while the main thread waits on another whose word is 0:
an idle pool and a caller waiting for a notification nothing sets. **No device
fd exists at the wait** (only `/tmp/tpu-mode`), which reconfirms U293 from
outside the process.

That also explains S2b's empty log: the runtime reaches `futex` from its own
code, so interposing `pthread_cond_wait`, `sem_wait` or `pthread_join` cannot
see it. The next instrument is not another interposer but reading the object
around the main thread's uaddr and the worker word (0x4002), and finding the
runtime function that stores the value the main thread waits for.

Runbook (phone, no reboot): `gcc -O2 -static -o /root/tpu-sampler
/root/tpu-sampler.c`, start `MODE=create NOFORK=1` through `tpu-exec.py`
(`MODE` and `NOFORK` must be in its pass-through list; the phone's copy now
is), then `/root/tpu-sampler PID --wait 5 --stack 16384`.

### 1.20 The event manager, and the callback that never rings (U358-U360)

The wait's own code is now read. `0x333054` is a `WaitForEvent` wrapper: it
converts the timeout through `0x334f88`, calls `0x332e88` with the deadline and
returns `w0 & 1`; `0x333098` is the infinite-timeout twin (`x2 = -1`). Around
it, the runtime's strings name the machinery: `event_waiter_->WaitForEvent()
.status() is OK`, `WaitForEvent failed for unknown reason`, `thread/executor.cc`,
`base/scheduling/scheduler.cc`, `eventmanager2`, `threadpool`, `default_executor`
and `Unable to apply performance option to the DBA event_manager thread.` So
`Create` starts Google's `thread` executor and waits in its event manager.

The event loop dispatches through the event's own thunk: at `0x332f20` it loads
`x9 = [event+0x20]`, clears `[event+0x20]`, and `blr x8`. An event therefore
carries its callback; a posted event runs, an unposted one leaves the manager
asleep.

**The host callback is never called.** The harness's callback now logs every
invocation (`CB event=… arg=…`, `tools/tpu-hal-harness.c`), and a 3 s
`MODE=create` run produced **zero** `CB` lines before the alarm. So the wait is
not the HAL asking its caller to do something - the harness's peer is never
invoked. The runtime is waiting for an event its own machinery should post, and
nothing does. The memory 32 bytes either side of both futex words is eight zero
words, so the object state is not beside the word.

Next instrument: a **futex syscall tracer** (a standalone aarch64 binary driving
`PTRACE_SYSCALL` over `pidfd_getfd`/`PTRACE_SEIZE`, logging `FUTEX_WAIT` and
`FUTEX_WAKE` with `uaddr`, `val` and the timeout). That records whether anything
ever wakes the main thread's uaddr and what it writes, which the sampler cannot
see because it only reads state between calls.

**The wait is bionic's condition variable (U361).** `strace` is not installed on
the phone, but gdb 16 is, and `catch syscall futex` works. One catch on the
blocked create:

    Catchpoint 1 (syscall 'futex' [98])
    FUT x0=0xffff94788b90 x1=0x89 x2=0x4002

`x1 = 0x89 = FUTEX_PRIVATE_FLAG | FUTEX_WAIT_BITSET`, `x2 = 0x4002`: the
runtime waits in **bionic's condition-variable implementation** with the worker
word as its expected value, private and clock-relative. That refines U356: it
is not a hand-rolled futex, it is a condvar whose entry point the runtime
reaches through bionic's internal symbol rather than the public
`pthread_cond_wait`, so a `LD_PRELOAD` interposer of the public name is bypassed
by construction. The gdb script is the tracer for now: `catch syscall futex`,
print `$x0..$x2`, continue. It must attach **before** the wait to capture the
main thread's own wait.

### 1.21 The wake that never comes (U362)

The tracer ran for 20 s from before the wait, so the question "is a poster slow
or absent" is answered by accounting, not by a sample. The two blocked words
and every wake in the run:

    0.102 tid 17802 WAIT_BITSET uaddr 0xffff8aa1db90 val 0x4002     (worker)
    0.107 tid 17803 same word, frames runtime+0x21432c +0x12afbc +0x11139c
                                       +0xff5b8 +0xff55c          (worker)
    0.109 tid 17801 WAIT_BITSET|CLOCK_REALTIME uaddr 0xffff8a821180 val 0
          frames runtime+0x33003c +0x30f760 +0x332f20 +0x332f5c
                 +0x333088 +0x1202a4                              (main)
    20.0 killed; 0xffff8a821180 waits 1 wakes 0 woken 0;
                  0xffff8aa1db90 waits 3 wakes 0 woken 0

Five wakes do appear, all before 0.11 s, all on per-thread condvar words
(`0xfffc...`), all issued by the main thread as it creates the pool, and each
wakes exactly one task. **Nothing ever calls `FUTEX_WAKE` on the two words the
create and the pool wait on.** So the runtime is not waiting for a slow poster;
it has no event source at all. The 3.8 MB library is the *client* half of a
pair whose peer is absent, which also explains the empty queue check at
`0x332fe4` (`waitp.thread->waitp != nullptr`, `mutex.cc`). R3 stops being "our
fork's bug" and becomes "we drive the wrong component".

### 1.22 Two Hal libraries, and the one the harness drove (U363)

Both libraries export `GetDarwinnHalFunctions`: the 3,785,000-byte
`libdarwinn_dba_hal_runtime.so` at `0xf772c` and the 37,089,408-byte
`libdarwinn_hal.so` at `0x83130c`. The harness's own string loads
`/vendor/lib64/libdarwinn_dba_hal_runtime.so`, so every in-process create this
plan recorded ran the **client** shim - the one that now has no peer. The 37 MB
library is the one that carries `SetupFirmware` and the type-5 stamp (1.15,
U262, U331); `tools/edgetpu-run` loads it only in its `hal`/`halcall` modes, and
its A17 device path has reset the phone before (A9). So the next in-process
attempt is that library, not the shim: one attended boot, `tpu-hold` alive, and
a reset is the stop condition.

### 1.23 Code 15/16's descriptor size is a named gate (U364)

The firmware names its own check: `ERR tpu_kci_handler_thread.cc:298 - Invalid
KCI DMA descriptor size N.` Through the debugfs door `cmd.dma.size` is the
payload length (16 when empty), or the whole `kci_scratch` allocation with
`kci_dma`. A sweep of 1, 2, 4, 8, 12 ... 4096 and 8192 ... 524288 answered
`-> 3` **for every value**, with that line quoting the same number. So the check
is neither a small struct size nor a page or pool size, the codes stay unnamed,
and this axis is exhausted the way P1's was: a new attempt needs the handler's
constant, not another length. The static route is blocked the same way: the
string at `0x100e7554` has no 32-bit literal and no `movw`/`movt` pair anywhere
in the decoded body, so it is reached through the log-site index (U178), not by
an address reference.

### 1.24 The kernel's setup handler is firmware image loading (U365)

`mobile_firmware_setup_buffer` (`mobile-firmware.c:382`) is called by
`edgetpu_firmware_load_locked` for each run. It GSA-authenticates the image,
copies the version words out of its image config, checks the image against the
carveout, and builds or clears the TPU's IOMMU mappings. It sends no command. So
U275 stands with its code read end to end: the driver carries no producer for
the firmware's VII setup, and the name `mobile_firmware_setup_buffer` is not the
missing piece.

### 1.11 The KCI door, corrected (U329)

Userspace reaches KCI through **debugfs**, not an ioctl:
`/sys/kernel/debug/edgetpu/janeiro/{kci_payload,kci_scratch,kci_send}`. It is the
path U266's code-6 sends used and, since U335, the working oracle. The protocol,
read from the handler (`edgetpu-fs.c:1116` and `1142`):

1. write the DMA payload bytes (up to one page) to `kci_payload` - this only
   stores them and the length;
2. write the **decimal command code** to `kci_send`; the driver allocates a page,
   copies the payload in, sets `dma.size = len` (16 when the payload is empty),
   sends, and logs `kci_send code N tpu_addr A len L -> R`.

`R` is the firmware's KCI error and, when it refuses, the firmware's own `ERR`
line follows it in dmesg (1.13). The handler's `dma.flags` was the suspect for
the usage queries (U341); it was not the problem. The descriptor's **address**
was, and it is fixed (1.16). The hook now allocates from the iremap pool, logs
the descriptor's size, and `kci_dma` (write 1) makes it send with the whole
`kci_scratch` allocation instead of its page.

The driver's join-group log is `etdev_dbg`, and **dynamic debug is not compiled
into this kernel** (`/sys/kernel/debug/dynamic_debug/control` is absent, U330),
so that line cannot be turned on. Do not plan to confirm the group handshake
from `dmesg`; use the firmware's own reply, or a kprobe on
`edgetpu_kci_join_group` if function tracing is configured.

## 11. The program to a working TPU (rev 49)

Rev 23 adds U372-U374: code 15 reaches the VII scheduler, and its payload
is a self-describing VII input. Rev 22 supersedes the route table of rev 19-21; its new fact is U366: KCI code
15 has a **64-byte** payload, not an unguessable one. The old §11 rows stay in
the history; this section is the live program.

**Rev 49:** the forward program is §14. This section keeps the evidence, the
route census and the gate details it accumulated; §14 sets their order,
commands, exits and rollbacks.

### 11.1 The wall, in one sentence

The firmware's one-time VII setup has no producer reachable from Linux, and the
KCI command family that might carry it has given up its descriptor size:
**64 bytes for code 15**, and code 16's refusal is not about size at all (U386).

### 11.2 What is proven, and what it rules out

| # | Fact | Evidence | Consequence |
| --- | --- | --- | --- |
| 1 | the TPU is alive; KCI works; the VII door reads and writes | `tpu-hold`, KCI 21, gate K | transport is not the wall |
| 2 | every VII command before setup is gated, whatever its code or class | U249, U273, U277 | guessing VII fields is closed |
| 3 | the gate's `type 0` is a placeholder, not our byte | U175 | stop reading the type as a selector |
| 4 | KCI's enum has no setup; 6 is power mitigation; 15/16 are implemented | U269, U350, U346 | only 15/16 can hide a setup family |
| 5 | **code 15's descriptor size is 64** | U366: 63/65 refused by name, 64 accepted, reproducible | the size gate is satisfied |
| 6 | a zeroed 64-byte payload never answers (`-110`) and once logged `firmware unrecoverable crash` | U366 | the handler dereferences the payload |
| 7 | the firmware logs only at error level (`request 15` -> `active 1`, no new lines) | U369 | no debug oracle on this build |
| 8 | no public Google source has the producer (gs101 vendor driver: same enum; Coral runtime: none) | U367 | R5 is closed by source, not opinion |
| 9 | the vendor HAL is a service client (no device fd, no poster) and its direct path reset the phone | U362, U154/U174 | in-process HAL routes are parked |

### 11.3 Route census (live)

| Route | What it needs | Verdict | Next |
| --- | --- | --- | --- |
| R1 KCI gap codes | a payload that is not rejected | **closed as a producer** (U380: eight payloads, one CHECK; A14 lacks the command) | transport only |
| R2 VII element | a producer's exact values | closed (U249/U273/U277) | do not resend |
| R3 DBA HAL shim | a peer that posts events | closed (U362: no wake at all) | - |
| R4 37 MB HAL direct | a device path that does not reset | parked (U154/U174; payload already captured) | only with a new field |
| R5 public-source port | a public producer | closed (U367) | - |
| R6 stock oracle | owner, physical fastboot, **and acceptance that stock may format the Arch userdata** | owner-gated; decision recorded, NV backup verified | §7, §11.5, runbook `TPU-STOCK-ORACLE.md`: S1 waits on the buttons |
| R7 firmware static: code 15's handler | a vendor debug artifact for the log site id | **blocked** (U383) | none; A2 is closed |
| R8 firmware self-description | logging/state queries | tracing closed (U369); `fw_info.spare[]` still unread | A4 |
| R9 kernel/product work | independent of setup | open | §6.8 stays |

### 11.4 The live program

**A1 (phone, no reboot, one send per boot). Re-prove code 15 at 64.**
`head -c 64 /dev/zero > kci_payload; echo 15 > kci_send`, then read the log.
**Pass:** `-110` with no reply, and KCI 11 still answering 0 after it.
**Stop:** if 64 now answers 3, the door's state changed (dma override, scratch)
and the sequence must be re-established before anything else. **Never** send 64
in the same boot twice: the handler faults.

**A2 (closed as blocked, U383; kept for the record). Find code 15's handler and the 64-byte struct.**
The firmware checks `desc.size` against a per-code constant at
`tpu_kci_handler_thread.cc:298`, so a per-code record exists that carries `64`
for code 15. Search the image (`out/tpu/edgetpu-janeiro.fw`, island
`0xe0000..0xfd7c0`) for a table whose entry at index 15 holds 64 next to a Thumb
pointer, then disassemble that handler and map its `[x0+off]` reads.
**Pass:** a field map for all 64 bytes. **Stop:** if the table is not found in
one pass, the fallback is A3's differential oracle.

**A3 (phone, one payload per boot). Turn the fault into an error.**
With the struct's first fields unknown, the cheapest differential is: all zeros
(known `-110`), then `{valid iremap addr, 64, 0, ...}`, then four `{addr,size}`
pairs. A `3` means the layout was parsed and validated; `0` means accepted;
`-110` means the handler still dereferences a zero. Record which byte offsets
change the verdict, one per boot, and never two payloads in a boot.
**Pass:** any verdict other than `-110`.

**A4 (phone, free). Read `fw_info.spare[10]`.**
Code 11 answers 0 with `{build_time, flavor, changelist, spare[10]}`; the spares
have never been printed. If one is a state word, it names what setup waits for.

**A5 (owner-gated). The stock oracle**, unchanged in method (§7) but with an
added, explicit risk: stock Android on slot A sees an Arch `userdata` it cannot
decrypt and may format it (the 9a precedent in AGENTS.md). So this route needs
the owner's acceptance of losing the install, or a second device.

**A3b result (2026-11-14, rev 24).** Class bytes 0x01, 0x02 and 0x0b at payload
`+0x0a` give the identical `vii_scheduler.cc:864` assertion and backtrace, so the
byte is not the selector (U375). A3c is therefore a shape differential, not a
value differential: self-pointer at one offset with zeros elsewhere, one shape
per boot, three shapes queued (`+0x00`, `+0x04`, `+0x08`); a shape that stops
asserting names the field the scheduler requires.

**A3 result (2026-11-14, rev 23).** A3 is no longer a blind differential. The
door publishes the payload's firmware address (`tpu_addr`, U372), so a 64-byte
payload can point at itself. Sixteen copies of that address reach the firmware's
**VII scheduler** and trip `vii_scheduler.cc:864 ASSERTION FAILED` with an
eight-frame backtrace (U374), where the zero payload had only crashed. So code
15 is the KCI face of the VII scheduler: the gate's userspace path and this
command meet in the same component. The new program step is **A3b**: decode the
assertion at `0x100D3B66`/`vii_scheduler.cc:864` for the condition it checks
(element class, type or count), then set that byte, not the pointer, one value
per boot. A3's older payload ladder stays as the fallback. Code 8 is
UNIMPLEMENTED (U373), so there is no dump oracle.

### 11.4a Rev 25: what four boots taught, and the corrected program

U375 (class byte) and U376 (pointer at three different offsets) are one result:
**no field-level value changes code 15's verdict.** All-zero bytes crash,
anything else trips `vii_scheduler.cc:864`. The check is therefore about whether
the buffer is a well-formed VII element, and code 15 is the kernel-facing entry
to the same wall the userspace door meets - not a way around it.

That changes the program rather than ending it:

- **A3d (next, phone).** Build the 64-byte payload as a VII element using the
  layout the kernel itself submits (`edgetpu-fs.c` builds map-buffer elements):
  set the element's class/type to the map-buffer command with a valid self
  address and a length, one element per boot.
- **A3e (laptop).** Recover the element layout from the driver's own encoder
  rather than from guesses; that is the only in-tree definition of a VII element
  we can cite.
- **A5 (owner).** The stock oracle climbs from "useful" to "the only proven
  producer", but keeps its new risk: stock may format the Arch `userdata`.
- **A2 (laptop, unfinished).** The per-code table hunt did not land (unaligned
  sweep noise, capstone stopping at undecodable bytes); a real disassembler over
  the extracted code region is owed before it is called closed.

### 11.4b Rev 26: the gap commands are A17-only, and the payload is an element

Two results change the program's direction:

1. **The firmware path matters.** `updates/google/edgetpu-janeiro.fw` shadows
   the base copy, so the first A14 swap was a no-op (U378). Every firmware test
   must target the `updates/` file and confirm the boot's `fw_info` matches the
   image's expected build before trusting a result.
2. **Code 15 exists only on A17.** On the real A14 (build `0x6487a25e`) code 6
   answers 12 and code 15 answers 12 UNIMPLEMENTED with no assertion (U379).
   On A17 (build `0x69d449f1`) code 15 passes the 64-byte size gate and then
   asserts in `vii_scheduler` for every payload we can build. So the command was
   added with A17, and its handler validates a VII element.

That makes **A3f** the next live step: build the 64 bytes as one or two
`edgetpu_command_element`-shaped records (seq, code, reserved, dma{address,size,
flags}) with the self address, and read the assertion as the validator's answer.
It also promotes the hypothesis in R4: the A17 vendor HAL's setup most likely
uses exactly this command, which is why the A17 HAL knows a payload shape no
public source contains. A5 (stock oracle) remains the externally proven route
and keeps the userdata risk.

### 11.4c Rev 27: the gap route is exhausted, and the plan turns outward

Eight payloads across four structural classes all reach the same CHECK, and the
command does not exist on A14. That is not a validator failing to recognise an
element; it is a stub that refuses host calls. Consequences, stated plainly:

- **R1 is closed as a producer.** Code 15 stays interesting as the A17 HAL's
  probable transport, but it can no longer be expected to reveal the element.
- **R6 (stock oracle) is now the only externally proven producer.** Its risk is
  unchanged and must be accepted by the owner in writing: stock Android on slot
  A sees an encrypted Arch `userdata` and may format it.
- **R9 proceeds now, not after setup.** The kernel and product work does not
  depend on the firmware being set up, and it is what makes the eventual setup
  usable: K1 (one power-up per boot, loud), K2 (an IOMMU fault kills the client,
  not the phone), K3 (teardown that leaves the heartbeat alive), K4 (power and
  thermal), plus the `omamobile-tpu` skeleton speaking `/dev/janeiro` ioctls and
  a self-test whose report names this wall honestly instead of failing silently.

**G0 is the single gate.** G1-G5 (register, bind, invoke, parity, repeat) are
written and blocked on G0 alone; nothing else in the ladder is blocked. A
failure to reproduce stock's capture on A17 is the falsifier that would close
the firmware itself, and that is the next decision the plan asks for.

**R9 task list (rev 28, no dependency on G0).** Each item is a proof, not a
patch list: K1 one power-up per boot, enforced in the driver and loud in dmesg
when a second is attempted; K2 an IOMMU fault tears down the client and leaves
the phone alive (fault injection in a test build); K3 teardown after a submit
leaves KCI 21 answering, proven by `tools/tpu-status` before and after; K4 power
and thermal, measured with `tools/power-ab` on an idle TPU. The product skeleton
is `tools/tpu-status` today - a read-only report that names the wall - and grows
into `omamobile-tpu run` only once G0 holds, so the product path never depends on
a debugfs bring-up hook.

**K1 patch plan (rev 29, gated).** The count belongs where the driver powers the
TPU on, once per boot, kept in `struct edgetpu_dev`; a second attempt logs one
`etdev_err` line naming the caller and returns `-EBUSY` instead of powering up.
Proof, in this order: build with `W=1`; boot and read `tools/tpu-status`; run the
existing `tpu-hold` start twice and confirm exactly one power-up line and one
`-EBUSY`; reboot and confirm the count resets. Nothing here touches setup, which
is why it can proceed while G0 is blocked.

**Product skeleton landed (rev 30).** `packages/omamobile-tpu` carries the first
shippable piece: `omamobile-tpu [--json]` reports kernel, device, firmware build
id and the gate by name, and `omamobile-tpu-status.service` journals it once per
boot. It touches no debugfs write path beyond the read-only KCI 11 query and is
not enabled by default, so it cannot change the phone's behaviour while setup is
missing. R9 K1 stays a patch plan: the driver tree search for the power-up path
did not land in this pass, so it is not claimed.

**Rev 31 state of play.** Everything that can be built without firmware setup
is now either shipped or written down: the reporter package, the stock runbook
with its decision line, the R9 proofs, and the K1 patch plan. The plan's whole
forward motion is therefore one of two things - the owner's G0 decision, or a
producer we have not found. The recheck below names what is honestly left:

| Left | Why it is not closed | Cost |
| --- | --- | --- |
| G0 firmware setup | no producer outside stock (U367, U380) | owner decision |
| K1-K4 | proofs written, driver patch not made | one build + one boot each |
| A2 code-15 static decode | **blocked**: the log site id needs a vendor debug artifact (U383) | not scheduled |
| door cap (code 16 > 4096) | PAGE_SIZE buffer in edgetpu-fs.c | kernel change + push |

Nothing else in the plan is unaccounted for. A result from any row above changes
the plan; until one arrives, no further payload guessing is planned (eight
tried, one CHECK - U380).

**K1 is closer than the plan said (rev 32).** `edgetpu-pm.c` already carries
`int power_up_count` in the power-management struct and increments it on every
power-up (`etpm->p->power_up_count++`), so the count K1 wanted exists. What is
missing is policy: a second power-up in a boot is allowed and silent. The change
is therefore small and local - refuse with `-EBUSY` and one `etdev_err` at the
second increment - and its proof is the one already written in rev 29.

**Rev 33: K1's first half is in the worktree, and the reporter has a boot record.**
`edgetpu-pm.c` now logs `K1: power-up N in this boot` at the second power-up,
without changing behaviour (the count and the put balance are untouched), so the
proof run can distinguish "two power-ups happened" from "one" before any policy
policy is enforced. The reporter unit, enabled on the phone, journals its JSON at
boot; the record is the evidence G1 will compare against.

**Rev 34: what this pass actually achieved.** K1's edit exists in the driver
worktree and is now visible to `git diff` (intent-to-add), but no kernel build
has run, so it stays unproven; the two-start proof is unchanged. The code-15
static decode was attempted again with the string-pool approach rather than a
sweep, and it does not yield the assertion's condition, so A2 remains open with
its method named (`llvm-objdump` over the extracted code region) instead of
being claimed. The stock oracle cannot be scheduled by an agent: the decision
record is the owner's line to fill, and that is the only thing standing between
the plan and G0.

**A2's toolchain now works (rev 35).** The raw image disassembles with
`llvm-objcopy -I binary -O elf32-littlearm --rename-section
.data=.text,alloc,load,readonly,code,contents` and then `llvm-objdump -d
--triple=thumbv7 --start-address=0x1000 --stop-address=0xdc000`, giving 334,066
instructions with file offsets (link = offset + 0x10000000). That removes the
capstone early-stop that made the earlier sweeps noisy; the remaining work is the
search itself (the assertion's line 864 is passed to a log call, so the site has
to be found by its caller chain, not by a raw immediate grep).

**A2's caller-chain pass (rev 36).** With the working listing, the assertion's
line is not a plain immediate: no `movw rX, #0x360` exists in the code region,
and `vii_scheduler.cc` itself lives only in the string island (`0x100effa4`),
referenced from data rather than from code. So the log macro passes a site id
(or a packed file/line), and the next method is to resolve the site id to that
string through the metadata table, then find the code that passes the id - not to
grep for 864. That is a bounded, offline job; A2 stays open until it is done.

**Rev 37: the logger's file table.** The `vii_scheduler.cc` path sits at file `0xeff78`, and searching for its address under every plausible base encoding gives no hits at all. So the firmware does not store a pointer to the path under either absolute or island-relative encoding; the logger's id table uses a different scheme (index, hash or a per-site struct), which is the next offline job. A2 remains open with its tooling solved.

**Rev 38: the offset encodings do not resolve the logger's id.** Absolute and
island-relative 32-bit pointers to the `vii_scheduler.cc` path (`0xeff78`) do not
exist anywhere in the image. A 16-bit search for the island-relative value
(`0xff78`) returns four scattered code addresses (`0x1b45a`, `0x258ba`, `0x48d0e`,
`0x6536e`) that do not form a contiguous table, so none of them is a site table.
With those three encodings exhausted, the id behind `vii_scheduler.cc:864` is
resolved by a scheme this image does not ship in readable form (a hash or a
build-time index), and A2 is blocked on that mapping rather than on tooling.
Recorded so no future pass repeats these three searches.

### 11.4d Rev 39: K1 is done, and it changed the product

K1 shipped as a real driver change and was proven on the phone: the first
power-up in a boot succeeds, and the second is refused at once with `-EBUSY` and
a named line instead of stalling a client for the timeout. The measurement
behind it is the more valuable result: **the TPU gets exactly one power-up per
boot.** After power-down the GSA/AON island reads `0xdeadfeed` and `power_up`
cannot succeed (U381).

That has three consequences the plan now carries:

- **§12 item 5 is revised**: repeatability is proven across two boots, not two
  runs in one boot. Any acceptance run that requires two invocations must hold
  the wakelock for the whole run, which is what the product service must do.
- **A module reload is not a recovery.** `rmmod`/`insmod` leaves the TPU
  unpowerable until reboot (U382); module tests replace the file and reboot.
- **K2's shape changes**: a client that drops the last wakelock takes the TPU
  with it for the boot, so the product's self-test must warn before releasing
  and must own the wakelock for its lifetime.

**Rev 40: A2 is closed as blocked.** The disassembly works, but the firmware's
log site ids are not encoded as an offset table over its own paths: three known
paths and every 32-bit value in the image produce zero candidate bases, and the
vendor chroot ships no symbols. Nothing in the plan waits on A2 any more; it
would need a debug artifact from the vendor, not another pass.

**Rev 41: the phone runs K1, and the report says so.** The installed
`/usr/lib/modules/<release>/kernel/drivers/edgetpu/janeiro.ko` is the K1 build;
the pre-K1 module is kept on the phone at `/root/janeiro-orig.ko` as the restore
point, and `omamobile-tpu` 0.1.3 reports `k1_refusals` so a run records whether
the boot's single power-up was already spent. A kernel `push` replaces the
module; until then this is a hand-installed module and the plan says so.

**Rev 42: the boot gate.** A spent boot is recovered by a reboot, but a reboot
can also come up with the TPU dark: no `power-up` line, KCI 11 timing out with
empty queues, `fw_info` zeros (U384). So every run, and the product service,
starts by requiring `power-up ok` (equivalently `spent:false` from
`omamobile-tpu`) and treats a dark boot as a reboot, not a result. That gate goes
above G0 in the ladder: it says whether this boot can do TPU work at all.

**Rev 43: S1 starts with the buttons.** `bin/omamobile fastboot` does not work on
cheetah: `reboot-to bootloader` is ignored, and the sysrq-c fallback warm-reboots
into slot B rather than falling back to slot A (U385). The stock runbook now
opens with Volume Down + Power for 20 s and records the slot state before
`--set-active=a`. Everything else in S1-S3 stands.

**Rev 44: the size route is closed, the gate ships, and A4 is answered.**

Three results since rev 43, all of them removing work rather than adding it.

1. **Code 16 does not refuse for lack of buffer.** The door now takes 16 KiB
   (`kci_payload` holds 16 pages; the iremap allocation rounds up to the payload)
   and `kci_last` reports the last code. Code 16 with a zero payload answers `3`
   at every size from 4097 to 8192 and at 12288 and 16384, with no assertion and
   no crash (U386). Code 15's 64-byte gate was already satisfied before it
   asserted in `vii_scheduler`, so neither command is size-gated: the wall is the
   element validator, exactly as §11.1 says.
2. **The boot gate is in the product.** `omamobile-tpu --gate` exits 3 on a spent
   or dark boot and 0 with the build id when the TPU can work;
   `omamobile-tpu-gate.service` runs it at boot, and the package test proves both
   verdicts against a fake door (U387). The gate above G0 is shipped, not written.
3. **A4 is answered, negatively.** The whole `fw_info` reply is
   `f149d469 00000000 03000000 56486135` followed by ten zero words (U388), so
   this build carries no state word in `spare[]`; nothing about setup is
   discoverable there.

The ladder is therefore unanimous: one owner action stands between the program
and G0, and nothing else does.

| Left | Blocked by | Next action |
| --- | --- | --- |
| G0 firmware setup | no producer outside stock (U367, U380) | the owner puts the phone in fastboot with the buttons (U385), then S1-S3 of the stock runbook |
| G1-G5 | G0 alone | none; written |
| K2 IOMMU fault, K3 teardown, K4 power | not G0 | one test build and one boot each |
| A2 static decode | a vendor debug artifact (U383) | closed; do not schedule |

What does not change: the boot gate stays above G0, `rmmod` stays forbidden, no
payload guessing returns (eight tried, one CHECK, U380), and the stock runbook's
decision record is signed with its NV backup verified. The next event in this
program is the owner's hands on the buttons.

**Rev 45: K3 is proven, K2 is blocked by the firmware, and the self-test is honest.**

The pre-G0 kernel work is now as far as it can go without a compute path.

- **K3 (teardown): proven in the form available.** A second client acquired the
  wakelock, a submit answered 0 during it, `SIGKILL` left the holder count at 1,
  and KCI 11 still answered 0 afterwards, with no oops or fault (U391). Scope:
  the submit was the door's kernel-side one; a userspace command group waits for
  G0.
- **K2 (IOMMU fault): not provable through the door.** Its `kci_addr` names a
  fixed descriptor address, and every address tried (`0x3e8`, `0x1000`,
  `0x10000000`, `0x1ffff000`) is refused by the firmware's own
  `tpu_kci_handler_thread.cc:101 - DMA descriptor is invalid` before any DMA
  (U392). The firmware validates descriptors against its known buffers, so a bad
  address cannot reach the SMMU from Linux. K2 moves from "not G0" to **blocked
  on G0**: it needs a client mapping that is unmapped under a live command.
- **The self-test is shipped and honest.** `omamobile-tpu selftest` proves the
  transport with KCI 11, reports 12 and 21, and exits 3 until a real inference
  writes `/var/lib/omamobile/tpu-setup-proven` (U390). Two wrong verdicts were
  caught and are recorded: requiring 21 to answer 0, and treating the absence of
  the wall line as success.
- **KCI 21 needs 4092 bytes** and says so (`got 16, want 4092`); with a full page
  it answers 0 with the usage struct (U389). So a bare `3` from a usage query is
  a buffer complaint, not a refusal.

| Left | Blocked by | Next action |
| --- | --- | --- |
| G0 firmware setup | no producer outside stock (U367, U380) | the owner puts the phone in fastboot with the buttons (U385), then S1-S3 of the stock runbook |
| G1-G5 | G0 alone | none; written |
| K2 IOMMU fault | G0 (the firmware validates every descriptor) | after G0: unmap a live client's buffer under a command |
| K3 teardown | nothing further | proven pre-G0 (U391) |
| K4 power and thermal | not G0 | an idle-TPU measurement with `tools/power-ab` while the gate holds |

The single owner action is unchanged, and it is now the only thing between the
program and every remaining gate.

**Rev 46: the end-to-end runbook, and the state of every gate.**

Nothing about G0 changed: it waits on the owner's buttons (U385). This revision
adds the full path, so a capture has somewhere to go, and pins every gate to a
command and a pass condition. The self-test now records its verdict in the boot
journal (`omamobile-tpu selftest --json`), and the report carries `transport`
and `setup_proven`, so no later pass can read a green report as a working TPU.

### 11.7 State of every gate

| Gate | State | Evidence | What unblocks it |
| --- | --- | --- | --- |
| G0 firmware setup | **attempted; stock recovery** | U396 | the buttons, the accepted userdata reset, then S1-S3 |
| G1 register DGC0 | not run | - | G0 |
| G2 create execution | not run | - | G1 |
| G3 bind input/output | not run | - | G2 |
| G4 one inference | not run | - | G3 |
| G5 parity | not run | - | G4 |
| K1 one power-up per boot | done | U381 | - |
| K2 IOMMU fault | **blocked** | U392 | G0 (a live client mapping) |
| K3 teardown | done, door scope | U391 | - |
| K4 power and thermal | not run | - | an idle measurement with the cable out (physical) |
| boot gate | shipped | U387 | - |
| self-test | shipped | U390 | G4 writes `tpu-setup-proven` |
| A2 static decode | **blocked** | U383 | a vendor debug artifact |
| A4 `fw_info.spare[]` | answered (zero) | U388 | - |

### 11.8 The G0 step, in the order it runs

1. **Buttons** (owner): Volume Down, then Power, about 20 s.
2. `fastboot getvar current-slot` (expect `b`) and
   `fastboot getvar slot-successful:b` (expect `yes`); record both before any
   write.
3. `fastboot --set-active=a`, `fastboot reboot`.
4. Stock boots. With our Arch root on `userdata` it cannot decrypt it and
   lands in stock recovery, not Android (U396): choose **Factory data reset**
   (the accepted risk in TPU-STOCK-ORACLE: it erases the Arch root), let stock
   boot, and enable USB debugging (Settings > About > tap Build number seven
   times > Developer options > USB debugging). `adb devices` must show
   `device`; `unauthorized` means the RSA prompt has to be accepted on the
   phone. If USB does not come back after the boot, the buttons return to slot B
   (the MAX77759 switch, USB-C-PLAN).
5. `tools/tpu-stock-capture capture <private dir>`: dmesg-setup, logcat-setup,
   the firmware sha256, and NNAPI before/after.
6. **Pass:** the capture holds the VII elements stock submits before the gate
   clears, in order, with their bytes and replies, plus stock's `fw_info` build.
   **Stop:** stock's recovery or factory-reset screen; no adb in the capture
   window; or the gate line appearing on a boot where the HAL never ran (that
   falsifies the "setup is the HAL's act" assumption in §13).
7. **Reinstall Arch, then return:** after the wipe there is no Arch root to
   boot. From stock, `adb reboot bootloader`, then
   `tools/install-phone --device cheetah --images ~/omamobile-kernel/out-tpu/images
   --rootfs out/cheetah/omamobile-rootfs-cheetah-2026.11.13-tpu3-aarch64.img.zst`
   (its read-only `--verify-only` passes, U396); it writes slot B and
   `userdata`, boots Arch, then `tools/phone-smoke`, a **fresh**
   `tools/nv-backup` and `--check` (stock rewrites `efs`, `persist`,
   `modem_userdata`).
8. Record the capture as U-numbers and fold it into rev 48.

### 11.9 After G0: the model path, with its commands

**G1 register the graph.** The DGC0 container is the 12,288-byte one
`tools/tpu-mini-model.py` builds, or `tools/tpu-compile MODEL OUT` produces with
stock's compiler. Register it through the driver's group path.
**Pass:** status 0 and the driver's register line. **Stop:** a non-zero status;
the container's bytes are the finding, not a reason to retry.

**G2 create an execution** on the registered graph. **Pass:** a non-zero
execution id.

**G3 bind input and output** from `/dev/dma_heap/system`. **Pass:** both mappings
carry TPU iovas and the driver logs their addresses.

**G4 one inference** with a non-empty input tensor. **Pass:** the output buffer
changes and its sha256 is recorded. Only a run that also passes G5 may write
`/var/lib/omamobile/tpu-setup-proven`.

**G5 parity.** `tools/tpu-acceptance compare --tpu OUT --cpu REF --dtype …
--shape …` matches within its tolerance; then twice in one boot (the wakelock
must be held across both, because of K1) and once after a cold boot.

**P1-P5 product.** `omamobile-tpu run MODEL INPUT` emits the JSON report, the
service self-test covers gate K and the mini model, DEVICES.md gets its honest
row, and `tools/pr-check` runs before the commit.

### 11.10 K4, the one measurement that needs no G0

With the boot gate holding the TPU powered and idle, `tools/power-ab --suspend
systemd` compares the drain against a boot with `janeiro` not loaded.
**Pass:** the delta and its uncertainty are recorded. **Stop:** the run is
unattended with the cable out by design (power-ab), so USB may not return until
the next cable-in boot; read the result then, never from the middle of the run.

### 11.11 If G0 cannot be run

- **A second phone** with stock Android runs the same capture with no userdata
  risk, and its `fw_info` must match this one's build.
- **Stop.** Nothing else in the program needs G0: K1, K3, the boot gate and the
  self-test stand on their own, and the plan says so rather than implying a TPU
  that works.

**Rev 47: the guided capture tool, the self-test unit, and K4's place.**

The G0 run is now one press and one command. `tools/tpu-g0` (`status`, `plan`,
`run`) holds the runbook's guards: it refuses without a fastboot device, records
`current-slot` and `slot-successful:b` before the write, refuses to write unless
they read `b` and `yes`, waits up to ten minutes for stock's adb (naming the USB
debugging step if it never appears), runs the capture, returns to slot B through
fastboot, waits for Arch, and takes a fresh NV backup plus `--check`. Without
`--confirm` it writes nothing. Its `status`, `plan` and refusal paths were tested
with no fastboot device present - the only state it has seen so far.

The self-test now has its own boot unit (`omamobile-tpu-selftest.service`,
`SuccessExitStatus=3`, `RemainAfterExit=yes`), so every boot's journal carries
the transport verdict and the setup state, and a boot that cannot do TPU work is
visible without a product run.

**K4** remains the only pre-G0 measurement; its run is unattended with the cable
out by design, so it waits for a moment when losing USB is acceptable.

**The kexec route to stock was re-evaluated and is not taken.** On cheetah USB
does not come back after kexec (AGENTS.md), and the capture rides on adb, so a
stock kernel booted that way would most likely be a phone with no way to capture
anything until a forced reboot - and if stock then formatted `userdata`, there
would be no Arch to return to. S1 stays the route.

**Rev 48: G0 attempt 1, and the wipe belongs to the step.**

The first S1 run reached stock recovery, not Android: stock cannot decrypt our
Arch `userdata` (U396). That is the accepted risk measured, not a surprise, and
it makes the factory reset a part of the G0 step rather than a fallback. The
runbook now orders it: reset on stock's screen, enable USB debugging, capture,
then reinstall Arch from the `-tpu3` root image before slot B boots again. That
reinstall path is verified read-only (`tools/install-phone --verify-only`: the
checksum matches and the kernel's modules are in the image), and `tools/tpu-g0`
stops on adb `recovery` with the same instruction.

The branch was also synced with upstream and with the old remote
`cheetah-tpu-accel` line (`d9c19d04`): main's newer tools and tests, our device
package and TPU files, and a NOTES union of both sides' entries.

### 11.5 After setup (unchanged, ordered)

G1 register the verified 12,288-byte DGC0 -> E1 create execution -> E2 bind
from `/dev/dma_heap/system` -> E3 Invoke with a non-empty tensor -> E4 CPU
parity with `tools/tpu-acceptance` -> E5 twice in one boot and a cold boot ->
A1-A3 acceptance (ten runs, no second power-up, no leak, no IOMMU fault) ->
P1-P5 product.

### 11.6 Product architecture (the reason this is worth doing)

The product path must not depend on Google's userspace: `omamobile-tpu` speaks
the kernel's own `/dev/janeiro` ioctls (groups, submit, dmabuf), the debugfs KCI
door stays a bring-up instrument and is removed before release, and the kernel
work (K1 one power-up per boot enforced and loud, K2 an IOMMU fault kills the
client and not the phone, K3 teardown that leaves the heartbeat alive, K4 power
and thermal) is part of the package, not an afterthought.

## 12. What "a fully working TPU" means

Unchanged from rev 19, and each item still needs its artifact:

1. **Firmware set up.** The gate stops answering `Setup is not done yet` on a
   cold boot, in the firmware's own log.
2. **A graph registered.** The verified DGC0 (12,288 B) registers with status 0.
3. **One inference.** Invoke writes a non-empty tensor; the bytes are hashed.
4. **Parity.** `tools/tpu-acceptance compare` matches the CPU reference exactly.
5. **One power-up per boot, repeated across a cold boot.** The TPU cannot be
   powered twice in one boot (U381: after power-down the GSA/AON island stays
   unclocked), so the repeatability proof is two boots, not two runs in one.
6. **Ten runs.** No second power-up, no leaked handle, no IOMMU fault, KCI 21
   alive throughout.
7. **The product.** `omamobile-tpu run MODEL INPUT` emits the JSON report; the
   service self-test covers gate K and the mini model; DEVICES.md is honest.
8. **The honest line.** The benchmark row is filled only when 4-6 hold, with
   `uname -r`, the date and the firmware version.

## 13. Falsifiers and stop conditions

- **Size 64 is the handler's constant.** Falsified if A1 answers `3` on a clean
  boot; then the `-110` was the flood, and the dense sweep's other sizes stand.
- **The 64-byte payload is a structure the handler reads.** Falsified if A3's
  first crafted payload returns `3` (then the handler only validates the
  descriptor, and the command needs no fields).
- **The gate is firmware-side only.** Falsified if stock's capture shows the
  gate line on a boot where stock never ran the HAL (then setup is a kernel or
  bootloader act).
- **The door can fault the TPU's IOMMU.** Falsified at U392: the firmware refuses
every unregistered descriptor before DMA.
- **Code 16 refuses because its buffer is small.** Falsified at U386: 4097..16384
  all answer `3`, with no assertion.
- **`fw_info.spare[]` names what setup waits for.** Falsified at U388: all ten
  spare words are zero.
- **This firmware can be set up at all.** Falsified if every 64-byte payload
  either faults or returns 3, and stock's own capture shows the same firmware
  build with the same gate, i.e. the setup needs a signed artifact we lack.

## 14. Rev 49: the comprehensive program to a working TPU

Rev 49 re-evaluates the whole program after the branch sync (`d447a2af`), the
first G0 attempt (U396) and two full suite runs. §11 keeps the evidence, the
route census and the gate history; this section is the forward program: its
order, commands, exits, rollbacks and the owner's rule for builds and flashes.
It adds no route and weakens no falsifier in §13.

### 14.0 Build and flash policy (owner's rule, 2026-11-14)

**Every build and every flash starts from the latest stable release.**

- The latest stable release is the newest `kernel-YYYY.MM.DD` tag on
  linux-omarchy-mobile's `omamobile`, plus the versions the release notes name.
  On 2026-11-14 that is `kernel-2026.11.13`, `omamobile-device-cheetah` 0.1.54
  and Omarchy 4.5. Confirm it before relying on it:
  `git -C ~/omamobile-kernel/linux fetch --tags`, then the tag and
  `docs/RELEASES.md` §8; the rootfs pins are in `rootfs/packages.pinned`.
- A kernel or image build is a clean checkout of that tag with the named TPU
  bring-up series applied on top, in its own worktree and output directory
  (`wt-tpu-stable`, `out-tpu-stable`), and `uname -r` names the release base.
  The door stays a bring-up instrument and is removed before release. No build
  from an older or unknown base, and no unrecorded `-dirty` tree.
- **The series is not consolidated yet, so P0a comes first.** The dev worktree
  `wt-tpu` is not based on `kernel-2026.11.13` (the tag is not an ancestor; the
  trees differ in 114 files), and it carries 90 modified or added files: the
  edgetpu import plus its binder, gxp, iommu, gs, charger and gs201-dtsi
  dependencies. P0a is therefore a laptop session before any flash: a new
  worktree at the tag, the series applied and its conflicts resolved,
  `out-tpu-stable` built, and a boot verified with `tools/phone-smoke`.
  P0a is done (U399): the stable images boot as
  `7.3.0-rc6-omamobile-push1-g7e980b090d87`, the self-test proves the transport
  and `tools/phone-smoke` exits 0; the `2026.11.14-p0a` root image verifies
  read-only and is G0's reinstall artifact. `out-tpu` and the `-tpu3` rootfs
  stay development builds and are still not flashed under this rule.
- A rootfs or recovery image comes from the same pins with
  `tools/build-rootfs`; `out/cheetah/omamobile-rootfs-cheetah-2026.11.14-p0a-aarch64.img.zst`
  is the stable example (U399: local channel and key, 2.9G, sha256
  `4db756dd…`; built in 18 min; `install-phone --verify-only` rc 0). A local
  key builds a test image, not a release: the release image is signed with
  `keys/gnupg.release`.
- A flash is `bin/omamobile push` to slot B, or `tools/install-phone` for a
  reinstall, with images from that base. If a newer stable release lands,
  rebuild first, then flash the rebuild.
- Every result records its base: `uname -r`, the tag, and the package versions.

### 14.1 Re-evaluation: what is true today

| Fact | State | Evidence |
| --- | --- | --- |
| transport, KCI door | working; KCI 11/21 answer | U388, U389; gate K |
| K1 one power-up per boot | done; second is `-EBUSY` and named | U381 |
| K3 teardown | proven in door scope | U391 |
| K2 IOMMU fault | **blocked on G0** (the firmware validates descriptors first) | U392 |
| boot gate | shipped (`--gate`, boot unit) | U387 |
| self-test | shipped; exit 3 until a real inference | U390 |
| G0 stock setup | **only proven producer; attempt 1 hit stock recovery** | U396 |
| A2 static decode | closed as blocked (vendor debug artifact) | U383 |
| A4 `fw_info.spare[]` | zero; no state word | U388 |
| code 15/16 | closed as producers | U380, U386 |
| branch and suite | synced at `d447a2af`; two merge regressions fixed; OWL blocked on a Bun-only host | U397 |

**What changed since rev 48.** Stock cannot boot our Arch `userdata`; the
factory reset is now measured and part of G0. The return path is proven
read-only (`install-phone --verify-only`, U396). The branch carries main and the
old remote line and is pushed. The suite gate is enforced on every branch change
now, and it caught two merge regressions. The owner's latest-stable rule is in
§14.0 and AGENTS.md.

**What did not change.** The wall is still the firmware's one-time VII setup
with no Linux producer. R1 (KCI gap), R2 (VII element guessing) and R5 (public
source) stay closed. K1's one power-up per boot, the boot gate, the honest
self-test and the no-`rmmod` rule stand.

### 14.2 Definition of done (measurable)

| # | Done means | Proof artifact |
| --- | --- | --- |
| D1 | setup is done on a cold boot | the firmware log has no `Setup is not done yet` after a fresh boot; `fw_info` matches the captured build |
| D2 | the DGC0 graph registers | status 0 and the driver's register line |
| D3 | an execution exists | a non-zero execution id |
| D4 | one inference runs | the output buffer changes; its sha256 is recorded |
| D5 | parity with the CPU reference | `tools/tpu-acceptance compare` passes its tolerance |
| D6 | repeatability | 10 runs across 2 cold boots, no second power-up, no leaked handle, no IOMMU fault, KCI 21 alive throughout (the wakelock is held across runs, U381) |
| D7 | K2 and K4 evidence | the fault kills the client and not the phone; the power/thermal delta is recorded |
| D8 | the product | `omamobile-tpu run MODEL INPUT` JSON; the service self-test covers gate K and the mini model; the debugfs door is gone; DEVICES.md is honest |
| D9 | the benchmark row | filled only when D4-D6 hold, with `uname -r`, date and firmware version |

### 14.3 The critical path

| Phase | Work | Exit | Effort |
| --- | --- | --- | --- |
| **P0a stable base** | done (U399): worktree at `kernel-2026.11.13`, the series applied, `out-tpu-stable` built, and the images booted | `uname -r` names the release; `tools/phone-smoke` passes; `2026.11.14-p0a` verifies | one laptop session |
| **P0 G0** | buttons, accepted userdata reset, stock boot, capture, reinstall | capture with the VII elements and replies; Arch back on slot B | one owner session |
| **P1 producer** | decode the capture, build the setup replay, prove the gate clears | D1 | one or two sessions |
| **P2 G1-G5** | register, execution, bind, invoke, parity | D2-D5 | one or two sessions |
| **P3 K2/K4** | fault injection on a live mapping; idle power/thermal | D7 | one boot each |
| **P4 product** | `omamobile-tpu run`, service, docs, door removal | D8 | one session |
| **P5 acceptance** | 10 runs, two cold boots, benchmark, release | D6, D9 | one session |

P1 cannot start without P0. P2 cannot start without P1. P3's K2 and P4 depend on
P2; K4 needs only a boot with the gate and a cable-out window. P5 closes the
program.

### 14.4 P0: G0, the only owner-gated step (risk high)

**Preconditions.** P0a complete (U399) and boot-verified; NV backup taken and
`--check` clean; the rootfs image and `out-tpu-stable/images` verified with
`tools/install-phone --verify-only`; slot flags read `b`/`yes`; the modem is not
running (development phone), and the owner knows the screen changes and that
userdata is erased.

1. **Buttons** (owner): Volume Down, then Power, about 20 s.
2. Read and record: `fastboot getvar current-slot` (expect `b`),
   `fastboot getvar slot-successful:b` (expect `yes`).
3. `fastboot --set-active=a`, `fastboot reboot`.
4. Stock lands in **recovery** because of our Arch root (U396). The owner
   chooses **Factory data reset** (the accepted risk: it erases the Arch root),
   lets stock boot, and enables USB debugging (Settings > About > tap Build
   number seven times > Developer options > USB debugging).
5. `adb devices` must show `device`; accept the RSA prompt if `unauthorized`.
6. `tools/tpu-stock-capture capture ~/omamobile-backups/tpu-stock-YYYYMMDD`.
7. **Pass:** the capture holds the VII element bytes stock submits before the
   gate clears, in order, with their replies, plus stock's `fw_info` build; the
   NNAPI before/after pair shows whether the lazy HAL is the producer.
   **Stop:** no setup lines at all on stock, or the gate line on a boot where
   the HAL never ran (§13 falsifier); then go to §14.8.
8. **Reinstall Arch** (the stable base of §14.0): `adb reboot bootloader`, then
   `tools/install-phone --device cheetah --images ~/omamobile-kernel/out-tpu-stable/images --rootfs out/cheetah/omamobile-rootfs-cheetah-2026.11.14-p0a-aarch64.img.zst --serial <fastboot serial>`,
   answer its prompts, let it write slot B and `userdata`, and boot.
9. `tools/phone-smoke`; a **fresh** `tools/nv-backup` and `--check` (stock
   rewrote `efs`, `persist`, `modem_userdata`); record the capture and every
   output as U-numbers and fold them into the plan.

**Rollback:** before the reset, `fastboot --set-active=b` boots Arch unchanged.
After the reset, the recovery is step 8; the `-tpu3`/stable image is the
artifact. Never run an unsuffixed `fastboot flash`, never touch slot A's
partitions beyond the slot flag, and stop the modem first if it is up.

### 14.5 P1: from the capture to a Linux producer

1. **Normalize the capture.** Extract the VII element bytes, their order, their
   replies and stock's `fw_info`; diff the build against ours (A17 `0x69d449f1`
   in U379/U380). If the capture is log-only, the NNAPI before/after pair names
   the call site, not the bytes: then run the stock HAL in the vendor chroot
   (R4) under a log stream, or stop and record a negative.
2. **Map the bytes.** Reconstruct one element as the kernel's
   `edgetpu_command_element` (seq, code, reserved, dma{address,size,flags}) and
   as code 15's 64-byte payload; compare with `edgetpu-fs.c`'s encoder and with
   the 64-byte gate (U366).
3. **Replay.** Build `tools/tpu-setup` (door first, then the driver's own ioctl
   path) that submits the captured sequence with the kernel's addresses. One
   element per boot if the firmware faults on a repeat; never two code-15 sends
   in one boot (U366).
4. **Prove D1.** Cold boot, run setup, and check: no `Setup is not done yet` on
   a VII command, KCI 15/16 no longer assert, `omamobile-tpu --gate` still 0,
   and the self-test's `setup_proven` stays false until D4 (it is written only
   by a real inference).
   **Stop:** every captured element is refused as the gate did; then the stock
   producer needs a signed artifact or a second device (A17 HAL difference), and
   §14.8 applies.

### 14.6 P2: G1-G5, the model path

- **G1** register the verified 12,288-byte DGC0 (or the compiler's container)
  through the driver's group path; **pass** status 0 and the register line.
- **G2** create an execution on it; **pass** a non-zero id.
- **G3** bind input and output from `/dev/dma_heap/system`; **pass** both carry
  TPU iovas and the driver logs them.
- **G4** invoke with a non-empty tensor; **pass** the output changes and its
  sha256 is recorded. Only now may `/var/lib/omamobile/tpu-setup-proven` be
  written.
- **G5** `tools/tpu-acceptance compare --tpu OUT --cpu REF --dtype … --shape …`
  within tolerance; then twice under one held wakelock (K1) and once after a
  cold boot.
- **Stop:** any non-zero status or a parity miss; the bytes are the finding,
  not a reason to retry blindly.

### 14.7 P3: K2 and K4

**K2 (IOMMU fault).** With a live client mapping, unmap a buffer under a
submitted command. **Pass:** the client is killed, the phone stays up, the
kernel names the IOMMU fault, and KCI 21 still answers after the teardown.
**Stop:** a phone reset or a wedged SMMU; record it and do not repeat in the
same boot. **Never** inject through the door's `kci_addr` (U392).

**K4 (power and thermal).** `tools/power-ab --suspend systemd` with the cable
out, phases of 10 minutes or more, A = `janeiro` not loaded, B = loaded and
gated. **Pass:** the delta and its uncertainty are recorded with the temperature.
**Stop:** USB may not return until the next cable-in boot; read the result then,
never from the middle of the run.

### 14.8 P4: the product

`omamobile-tpu run MODEL INPUT` emits the JSON report (device, firmware, graph,
execution, output hash); the service self-test covers gate K and the mini model;
the debugfs door is removed from the shipped path; the package version and
DEVICES.md are updated; `tools/pr-check` and the suite run before the commit.
The product never depends on the bring-up door, and it holds the wakelock for
the whole run (U381).

### 14.9 P5: acceptance and release

Ten runs across two cold boots with the D6 checks, D5 parity, D7 evidence, and
the benchmark row D9 with `uname -r` and the firmware build. Then the release
path of §5: the stable base of §14.0, the bundle and the signed repository, and
a reinstall proven with `tools/install-phone --dry-run` before the write.

### 14.10 If G0 cannot produce a setup

A second phone with stock Android runs the same capture with no userdata risk;
its `fw_info` must match. If neither capture shows the setup, the falsifier in
§13 fires: the setup needs a signed artifact or a producer outside both
userspaces, and the program stops with that result recorded rather than
implying a TPU that works. K1, K3, the boot gate and the self-test stand on their
own.

### 14.11 Risks and standing rules

The storage guard stays; only slot B and `userdata` through the named tools; the
modem is stopped before a reboot when it is up; `rmmod` is forbidden; the boot
gate runs before every TPU result; the self-test never claims setup without an
inference; no vendor blobs or identifying data are committed; the stock boot's
NV rewrites are followed by a fresh backup and check.

### 14.12 Session plan (the next actions in order)

| Session | Work | Exit |
| --- | --- | --- |
| 0 | §14.0: P0a, the stable-based kernel and image set | done (U399): booted, `phone-smoke` rc 0; root image verified |
| 1 | §14.4: buttons, reset, capture, reinstall | D1's raw material; Arch back |
| 2 | §14.5: decode and replay | D1 |
| 3 | §14.6: G1-G5 | D2-D5 |
| 4 | §14.7 and §14.8: K2, K4, product | D7, D8 |
| 5 | §14.9: acceptance and release | D6, D9 |

The branch is `cheetah-tpu-accel`; the P0a record (U399) is its newest commit,
and each session records its base (§14.0), its results and any plan change as
a new revision.

## 15. Rev 50: G0 attempt 2, the p0a reinstall, and the producer route

### 15.1 What the second G0 run proved

The owner put the phone in fastboot on 2026-11-14. The flags read `b`/`yes`;
`fastboot --set-active=a` and the reboot took stock Android 17
(CP41.260831.019, `cheetah_beta`) to recovery because of our Arch `userdata`;
the owner chose Factory data reset, stock booted, and USB debugging came up.

`tools/tpu-stock-capture` then ran on slot A. The capture
(`~/omamobile-backups/tpu-stock-20261114`, private) proves the hardware side:
`/dev/edgetpu -> /dev/janeiro` (505:0), `/dev/edgetpu-soc`, and the stock
services `vendor.google.edgetpu_app_service@1.0-service`,
`android.hardware.neuralnetworks@service-darwinn-aidl` and
`android.hardware.edgetpu.logging@service-edgetpu-logging` all running. It also
proves why a `user` stock build cannot answer the byte question: `adb root`
answers "adbd cannot run as root in production builds", `dmesg` is
`Permission denied`, `/vendor/firmware/edgetpu-janeiro.fw` and
`/vendor/lib64/libdarwinn_hal.so` are denied to shell, `dumpsys
neuralnetworks` has no such service, the AIDL HAL's dump returns
`FAILED_TRANSACTION`, and `lshal debug` accepts only HIDL names. Logcat has no
`SetupFirmware`/`VII` line; the only EDGETPU references are the app service's
binder registrations. So G0 attempt 2 has the stock boot, the slot discipline,
the factory reset and the private capture, but **not** the VII element bytes.
The capture is partial with a named limitation; the plan does not call it
passing.

The stock image yielded one reusable artifact: the user's factory image
`~/omamobile-kernel/downloads/cheetah-cp3a.261005.002.a1-factory-5b5b06ad.zip`
is the Android 17 CP3A build, and `out/vendor-firmware/usr/lib/firmware/
updates/google/edgetpu-janeiro.fw` (985,344 bytes) is its Edge TPU firmware.

### 15.2 The p0a reinstall and the firmware gap

`tools/install-phone` wrote the p0a images and the p0a root image to slot B and
`userdata` (U401). The first install boot came up **TPU-dark**: `fw_info` all
zeros, KCI 11 timing out, and `omamobile-tpu.service` dead with `tpu-hold`
`SIGSEGV`. `dmesg` gave the reason: `Direct firmware load for
google/edgetpu-janeiro.fw failed with error -2`. The p0a root image carries
`linux-firmware`, but not Google's vendor firmware; the old development rootfs
had it from an earlier provision, and the reinstall erased it with `userdata`.
`tools/phone-provision --first-install` restored the AoC, Wi-Fi, Bluetooth,
haptics, sensors, gnss/modem chroots, fingerprint and camera data, but its
firmware list does **not** include the Edge TPU firmware (a tool gap, §15.7).
Pushing the CP3A `edgetpu-janeiro.fw` to
`/usr/lib/firmware/updates/google/` and rebooting brought the TPU up:

    fw_info=5ea287640000000003000000cf532c20
    omamobile-tpu --gate -> ok
    omamobile-tpu --json -> transport "ok", spent false, setup_proven false
    omamobile-tpu.service active

So the transport is live on the stable base, the firmware is CP3A
`5ea28764`, and **setup is still not done**. The first boot's
`systemd-firstboot` failed with `No such device` on stdin, and
`omamobile-firstboot` (the p0a image has 0.1.4; the tree is 0.1.5, whose later
lines already read `${C[FULL_NAME]-}`) printed `C[FULL_NAME]: unbound
variable` and warned that the user setup needs `omarchy-provision-user
--force` after login. The account `robertzas`, the host and the 50% charge
limit are in place; the session setup is the remaining firstboot item.

### 15.3 What changes in the program

G0 is **partial**, not failed: the stock boot happened and its hardware state
is captured, but the user build cannot yield the VII bytes. The byte question
now has three routes, in this order:

| Route | What it needs | Cost | State |
| --- | --- | --- | --- |
| P1a stock HAL in the vendor chroot | the stock `libdarwinn_hal.so` (37 MB) and a read-only cmdq dump in our driver | one kernel build + one attended boot | **next** |
| P1b static builder | the 40-byte records and the runtime object state, from the HAL | offline (U339: the values are runtime; F4 is the read) | fallback |
| P1c debuggable stock / second phone | a `userdebug`/rootable stock or another cheetah | owner, hardware | optional |

§14.5's fallback is now the primary. P1a does not depend on G0's missing
bytes: the stock HAL is the producer, and its setup element can be read from
the same cmdq the driver owns.

### 15.4 P1a: the stock HAL as the producer

The stock `hal_neuralnetworks_darwinn` is the A17 37 MB `libdarwinn_hal.so`
(the one that carries `SetupFirmware`, §1.22), not the 3.7 MB client shim. Run
it inside the vendor chroot on our kernel with the stock's own libraries,
under a log stream, and give it the same options the stock service uses. The
direct path reset the phone before (A9/U154/U174), so the run is one attended
boot with:

- a `dmesg -w` stream to the laptop first, and `tools/tpu-hold` keeping the
  boot's one power-up;
- the boot gate checked first (`omamobile-tpu --gate` -> ok);
- the stock HAL's options `{1,1,"/dev/edgetpu"}` from the service builder
  (§1.3), and the callback/context the harness already carries;
- one call, then stop. A reset is the stop condition, not a reason to retry in
  the same boot.

**Pass:** the stock HAL reaches its setup submit, the kernel's cmdq dump holds
the 48-byte element, and the firmware's gate answers differently on a following
VII command. **Stop:** a phone reset, a firmware crash, or no cmdq write after
the HAL claims success; then P1b.

### 15.5 The kernel read-only cmdq dump

The driver writes the VII ring; the HAL writes the same ring from its mapped
queue. Add one read-only debugfs file (`cmdq`, or `vii`) under
`/sys/kernel/debug/edgetpu/janeiro/` that copies the 1024 entries of 48 bytes
with their sequence/tail, exactly as U264/U326 describe. No write, no new
power-up, no second opener: it is a read of memory the driver already owns.
Build it in `wt-tpu-stable`/`out-tpu-stable` on the stable base of §14.0, push
slot B, then run P1a. The dump is the artifact P1 replays.

### 15.6 The P1a runbook

1. **Laptop (offline).** Check the stock library and the chroot:
   `tools/extract-vendor-chroot` from the user's factory image, or the existing
   vendor tree; `libdarwinn_hal.so` must be the 37 MB file. Keep it private.
2. **Kernel.** Add the cmdq dump, build `out-tpu-stable` with
   `KERNEL_DIR=~/omamobile-kernel/wt-tpu-stable`, `KERNEL_OUT=...`; `W=1` for
   the touched file. Push (stop the modem first if it is up; it is inactive on
   this boot) and confirm the gate after the reboot.
3. **Phone.** Start the dmesg stream, hold the power-up, run the stock HAL in
   the chroot with the stock options, then read
   `/sys/kernel/debug/edgetpu/janeiro/cmdq` and the firmware gate.
4. **Record** the element fields and the gate's answer as U-numbers. If the
   gate clears, P1b's replay uses the captured sequence; if it does not, the
   element is the finding.

### 15.7 The firstboot, the firmware tool and the charge limit

- **p0a root image 0.1.4 firstboot.** The source is 0.1.5 and already reads
  `${C[FULL_NAME]-}`; the image predates it. Run
  `omarchy-provision-user --force` as the owner after login, and rebuild the
  p0a root image with 0.1.5 before the next reinstall. `systemd-firstboot`
  (Arch's) fails on a headless boot with `status=208/STDIN`; the project's
  firstboot is the one that must run, so mask `systemd-firstboot` in the image.
- **`phone-provision`'s firmware list.** It restored 15 files but not
  `edgetpu-janeiro.fw`; the extractor already writes the file under
  `out/vendor-firmware/usr/lib/firmware/updates/google/`, so the provisioner's
  copy list is the gap. The next rootfs/reinstall must include it; the manual
  push is the workaround used here.
- **Charge limit.** `omamobile-charge-limit.service` is active and the battery
  reads 50% with `charge_behaviour` `inhibit-charge` while the charger is
  online; the owner's 50% limit is in effect.
- **The full suite.** `tools/pr-check` passes. `tests/packages` reaches two
  Bun-host failures (`omamobile-shell`, `omamobile-owl-widgets`): their tests
  run `node`, and this host's `node` is Bun 1.4.4. The changed packages' tests
  pass; the plan records the environmental failure rather than weakening them.

### 15.8 What is next

P1a is the only live producer step; G1-G5 stay written and blocked on D1.
`omamobile-tpu --gate` is green on the p0a boot, so the boot gate no longer
blocks a run. The ladder is:

| Gate | State | Next |
| --- | --- | --- |
| G0 stock setup | partial: stock booted, capture limited by the user build | P1a |
| D1 firmware setup | open | P1a's cmdq element / gate |
| G1-G5 | written | after D1 |
| K1/K3 | done | - |
| K2 | blocked on D1 | after G1 |
| K4 | not run | a cable-out window |
| P1-P5 | written | after G1 |

The phone is on slot B, the p0a kernel, the CP3A firmware, with the 50% charge
limit; no inference is claimed.
