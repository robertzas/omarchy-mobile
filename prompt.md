# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-15, rev 83.** Read this first in a new context, then `AGENTS.md`,
`device/cheetah/TPU-PLAN.md` (the plan of record, rev 83) and
`device/cheetah/TPU-STATUS.md` (U460 at the top). The full log is
`device/cheetah/TPU-HISTORY.md`; the stock capture runbook is
`device/cheetah/TPU-STOCK-ORACLE.md`.

**The goal is not met: no model has run on the TPU and no inference is
claimed.** The userspace chain is solved for bring-up: the app service's
`getEdgeTpuFd` is patched, the HAL and the TFLite delegate both get the
device fd and send the runtime's type-0 sync, and the firmware refuses them
with KCI 9 `FAILED_PRECONDITION` / `Setup is not done yet ... type 0`. The
firmware's one-time setup is the only blocker.

**U456 refuted the rev 78 lead.** The real KCI OPEN_DEVICE is correct: the
driver logs `OPEN_DEVICE: mailbox_map 0x2 priv 1 vcid 1 first 1 state_ret 0`
and the firmware returns 0, but the 16 type8 commands still answer
`0xf000009`. The open is not the producer; do not test it again.

**U457 closed KCI 6.** The R8 probe sent class 14, 15 and 16 and every send
answered 14 (UNAVAILABLE), like class 0; `kci_result` is the payload echo, not
the response. Do not spend another boot on KCI 6. Offline, the `+0x158` writer
is the Thumb `FUN_100c16c0`; it and the consumer `FUN_100bd9b8` have no
direct, pointer or `movw/movt` reference in the raw image, so the dispatch is
relocated or built at load. The next work is that registration path (G0a), not
another KCI probe. The stock slot-A oracle stays deferred: the 2026-11-14
attempt was a `user` build with no adb root/dmesg/vendor files, and a second
attempt would wipe `userdata` for no capture.

**U458 cleared the Tachyon app-UID check.** On the vendor-domain chain the
29 KB client with `TPU_UID=10000` (the runner reads `TPU_UID`, not `UID`)
printed `create: OK`, `uid=10000 privileged=1`, then `createSession: NOT-OK
... service 13 "Failed to connect to the EdgeTPU service"`; UID 1000 had
returned service 12. The app service must stay on the system binder (its
`libsensor.so` needs the system `IPermissionController`), so the next test is
the system-domain client/app-service pair, not another firmware probe. No
setup line, no session and no inference.

**U459 located the wall in the app service.** The vendor service on vndbinder
still leaves `createSession` at service 13, so the app service is the peer the
vendor Tachyon service cannot reach. A vendor-domain app service with a new
`libbinderperm.so` shim passes `IPermissionController` and fails at
`SurfaceControl` from `libandroid_runtime`; its system runtime cannot mix with
the vendor `libbinder`. Restarting the system vendor service and Tachyon
service after the app service still leaves the system client timing out at
`create`. No setup, no session, no inference.

**U460 found the setup type.** The element's `+12` word is the command type.
Code 0, code 1 and code 256 (`+9=1`) all hit the gate; with `+12=1` the first
element answered `9/0x14140000` (not `0xf000009`), the second answered
`9/0xf000009`, and the log had one `type 0` gate line (the second). The setup
handler is reached, but its payload/global scratch is rejected with
`0x14140000`. The A17 HAL's setup element carries 1 at `+12`; the A14
`make_elem`'s 0 is the A14's only. The next test is the setup payload's
scratch table, then the `+0x159` completion — not another element-code sweep.

## 0. The correction that matters (U440)

For two days the plan called `0x1610cc` in
`libdarwinn_dba_hal_runtime.so` "the runtime's setup sender". Decompiling it
with the correct Ghidra image base (0x100000, so add it to the old
file-relative offsets) proves otherwise:

- `0x2610cc` is `VirtualDevice::Setup`: it checks `this+0x198 & 1`, builds one
  0x28-byte command per object on `[this+0x68, this+0x70)`, sends one **sync
  VII command** per cluster with the byte at `this+0x248`, and sets
  `this+0x198 = 1`. `0x261744` logs `Sync VII command enqueue failed
  temporarily. Re-trying.` and `Sync VII command failed: error_code=%u`.
- `0x260df4` (called just before it) is a fatal-error formatter
  (`Virtual device has encountered a fatal error: %s.`).
- `0x2629d0` calls `Setup`, then `0x261bd4` ("execute deferred requests").

So the type-0 command in the U435-U439 runs **is the runtime's sync**, not the
firmware's setup. The `firmware_setup_done_` flag means "my command list is
synced". The earlier claim that no AP-side producer exists was wrong: U460
shows the setup is the element's `+12` type 1 (the A17 HAL's setup element;
the A14 `make_elem` leaves it 0). The runtime's type-0 sync is gated until
that setup completes; with `+12=1` the first command reaches the setup handler
but still returns `9/0x14140000`.

## 0.1 The producer after U456

The real KCI OPEN_DEVICE is sent with `first_open=1` and accepted
(`OPEN_DEVICE: mailbox_map 0x2 priv 1 vcid 1 first 1 state_ret 0`), and the
VII gate stays closed. The open is not the producer; rev 78's first_open
hypothesis is refuted.

KCI 6 is closed: U457 sent class 14, 15 and 16 and every send answered 14
(UNAVAILABLE), like class 0. `kci_result` is the payload echo; only `kci_last`
is the return code. The offline lead is the setup handler: the `+0x158` writer
is the Thumb `FUN_100c16c0`, and neither it nor the consumer `FUN_100bd9b8`
has a direct branch, absolute pointer or `movw/movt` pair in the raw image.
The dispatch is relocated or built at load; the setup type is at `+12`
(U460), and the next work is the setup payload's scratch table and the
`+0x159` completion (G0a), not another KCI or element-code probe. The
51-entry table at `0x10001414` is the IRQ vector table, not the KCI code
table. U459's userspace result leaves the app-service route separate: a
vendor-compatible app service or a system Tachyon service that answers
`create` is still the userspace blocker.

## 1. What the firmware itself says (the lead)

The A17 firmware image (`/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`,
1,039,168 B, sha256 `7ea9100f…`) contains, in the VII-handler rodata:

```
Setup is not done yet received a command of type %d.
Global scratch is too small to for fallback array allocator, %u bytes needed.
Setup is already done, yet received another setup command.
No global scratches were provided in setup command.
```

This is a **distinct setup command carrying global scratch buffers**, sent
once per firmware boot, outside the gated VII command path. The gate refuses
every VII command until it has run.

**KCI code 6 is the prime suspect.** The kernel's KCI enum deliberately skips
6 (`KCI_CODE_SHUTDOWN = 7`), the stock `janeiro.ko` has no named sender for it,
and `edgetpu-fs.c` calls it "the one code the header leaves out". Unlike every
other absent code, code 6 **examines its DMA payload**: a zero/short payload
answers `3` (invalid argument), and the same code with a mapped 512 KiB
scratch and the HAL's 128-byte type-5 payload answered `12` (unimplemented) on
the A14 image (U276). The `3` is consistent with "No global scratches were
provided in setup command": a zeroed descriptor is an empty scratch list.
U269's "KCI is not a route" was withdrawn by U272/U276; the handler exists,
the payload schema is what is missing.

## 2. Current state (verified 2026-11-14 ~23:10 MST)

- Phone on **slot B**, Arch Linux ARM, root over USB SSH; the slot is marked
  (`01 06 00 00`, U416), so a reset returns to B. The phone reset twice this
  session: the held GXP map's SysMMU fault (U444) and the DBA setup error 9
  run (U447).
- Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`
  (`kernel-2026.11.13`, `36d61a337`, + the TPU series at `7e980b090` + a
  read-only `viiq` debugfs), built in `wt-tpu-stable`, output
  `out-tpu-stable`, pushed to slot B.
- **Firmware: the CP3A image**, sha256
  `7ea9100fc1bd0a6c42f6dd0a5593eeb017fd7b7d629795d9e84aac6c8984ec15`, at
  `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`. The CP2A image is
  kept as `…fw.cp2a` (985,344 B, sha256 `145993a4…`).
- **Chroot: the CP3A HAL pair**, `/var/lib/omamobile-tpu/chroot`:
  `libdarwinn_hal.so` 33,448,672 B, `libedgetpu_util.so` 3,587,336 B,
  `libtachyon_core.so` 1,015,720 B, `libdarwinn_dba_hal_runtime.so`
  3,785,000 B, `libgxp.so` 2,012,912 B. The CP2A originals are `*.cp2a`.
- **The chain is fully up on the current boot**: system servicemanager, power
  HAL, vendor, tachyon, app service, DBA, HAL, all on `/dev/binder` with the
  system libbinder (U452). Every registration passes; the HAL connects to the
  power HAL. The app service's `getEdgeTpuFd` is patched for bring-up (U453)
  and opens `/dev/edgetpu`; the HAL  and the delegate reach the firmware's KCI 9 setup gate. The HAL still returns 2 with `hal_ == nullptr` and a
  CompilerSpawner EOF (the gxp/vendor-service path). U454 ran the same chain
  with `/dev/gxp` present and `gxp`/`janeiro`/`gsa` loaded: the real A17 NN
  service also sends the type-5 command and gates, and `GetDspFd` is not on
  its connector path. No `IDevice/default` is registered.
- **The NNAPI client loads** with the stub `libstatssocket.so` and reaches
  `DeviceManager::findAvailableDevices`; it waits for the missing HAL service.
  The runtime is not the blocker; the setup is.
- Battery at the owner's **50 % charge limit**, on the charger. One TPU
  power-up per boot: **reboot before any second `/dev/edgetpu` client.**
  `omamobile-tpu --gate/--json` uses the KCI 11 door and is safe.

## 3. G0b and G0c are closed; G0e's chain is up, and the setup answers error 9

**Result (U441/U442): negative** for KCI 6 and the payload sweep.

**Result (U443): G0c is negative**; the A17 Tachyon core is a stub.

**Result (U451): the DBA is not the producer; the HAL's sync is error 9.**
Every service starts, but the DBA only loads its HAL and waits; the
`Sync VII command failed: error_code=9` lines are the HAL's
`VirtualDevice::Setup` (KCI 9 = `FAILED_PRECONDITION`). The GXP core 0 + map
come up; with the map held the HAL's create returns 2 (the GXP's VD 1), and
releasing the map reset the phone. The app service stays on `/dev/binder`
(its addService finds no servicemanager; the HAL's connector status 2); the
NNAPI client waits for `IDevice/default` (the HAL's instance is
`google-edgetpu`). **Result (U453): the app-service permission wall is gone; the delegate
reaches the firmware.** Two 4-byte patches in the private app service binary:
at `0x8414` the `IsCurrentAppAllowed` call (`97ffff33`) becomes `f9000bff`
(`str xzr, [sp, #0x10]`, a null OK status), and at `0x841c` the status branch
(`b4000394`) becomes `14000004` (`b 0x842c`, the open). The first encoding
`f90007ff` stores at `[sp, #8]`, leaves the status garbage and aborts the app
service in `AStatus_delete`; use `f9000bff`. The original is `642bce25...`;
keep it. The delegate must run with `TPU_LP="$SYS_LP"`: the vendor-first path
looks on `/dev/vndbinder` and fails with status 13. With the system path it
gets the fd and sends the runtime sync; the firmware answers KCI 9, the same
gate as the HAL (`gate_lines` 1 -> 4). A second vendor-domain app service
cannot link (system `libsensor.so` needs `IPermissionController`), so the app
service stays on `/dev/binder`. The chain also copies `libnometrics.so` into
`/system/lib64` for the delegate's `DELEGATE_PRELOAD`. The next step is the
firmware setup producer (G0a's handler, G0c/G0e), not another app-service
permission or sync path.

**Result (U454): the element header and the KCI gap are closed.** The u32 at
element `+12` is a reserved field: 1..200 answer `0x9 / 0x14140000` while 0
answers the gate; the pushed `edgetpu-run-new` predates E12, so the earlier
`E12=0x35614856` run never applied it and the HAL's queue word was garbage.
KCI 17/18/23/28-31 answer 12 (UNIMPLEMENTED), 25/26/27 answer 9
(FAILED_PRECONDITION, the only codes that do), 20 answers 0 twice and with a
64 KiB scratch but writes a zero `kci_result`, logs no setup line and leaves
the gate closed, and 15/16/22/24 answer 3. The real A17 NN service
(`android.hardware.neuralnetworks@service-darwinn-aidl`, uid 10000) starts
with `libdarwinn_hal.so`, sends the 128-byte type-5 command
(`vii-payload` at `0xffefb000`) and gets the same `type 0` refusal; it then
aborts at `hal_ != nullptr` / `IDevice` registration after status 2 and the
CompilerSpawner EOF. The app service's `getDspFd` is a 3-instruction stub at
`0x8580`, but the NN connector has no `GetDspFd`, so it is not that abort.
`gate2` timed out in phase B before the dma-buf phase D/E. KCI 25/26/27
with the type-5 payload as a 64 KiB `kci_dma` scratch still answer 9 and
leave the payload untouched; a capstone scan found no `0x30a1` immediate, so
the log-table anchor is still open.

**Result (U455): the payload read is unconditional; the consumer is known.**
An element with the unmapped iova `0xdeadbee000` took a firmware Data Abort,
non-fatal crash, unrecoverable crash and watchdog reload; the phone stayed up.
The firmware reads the payload before the setup gate, so an unmapped iova is
never a probe. Phase D's dma-buf mapped and was readable, but its `0xff000a`
timeout followed that reload and is inconclusive. `G2CODE=5` still answered
`0xf000009`; the gate type is parsed from the payload, and the 128-byte
payload is type 0. `cmdsweep`'s 32-field flatbuffer still read type 0 for both
patterns and every single field. Ghidra decompiled `FUN_100bd9b8`: it returns
9 while `*(char *)(this + 0x159)` is clear; when set it clears the byte and
reads the global scratch list from `*(this + 0x214) + 0x148`, accepting a size
class of `0xe..0x10`. The producer of `+0x159`/`+0x158` is the next item. The
A14 `edgetpu-kci.h` has codes 0-14 with 6 skipped; 25/26/27 are A17-specific.

### 3.1 Clean boot (announce it; stop the modem first)

```sh
tools/phone-ssh 'pkill -f "[e]dgetpu-run-new"; systemctl stop omamobile-modem'
# wait for it to end ("failed" by design, about 40 s), then:
tools/phone-ssh 'sync; systemctl reboot'
# after it returns:
tools/phone-ssh 'cat /proc/uptime; omamobile-tpu --gate; omamobile-tpu --json'
```

The bracket in `[e]dgetpu-run-new` is required; an unbracketed `pkill -f`
matches the remote shell's own command line and kills it before the reboot.

### 3.2 Prepare the chroot and power the TPU once

```sh
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "mountpoint -q $R/dev || mount --bind /dev $R/dev; \
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc; \
  ln -sfn janeiro $R/dev/edgetpu; ln -sfn janeiro $R/dev/edgetpu-soc"
tools/phone-ssh 'ls -l /root/tpu-hold; setsid /root/tpu-hold >/tmp/hold.log 2>&1 & sleep 3; dmesg | grep -E "power-up|Core 0|kci" | tail -5'
```

`tpu-hold` opens `/dev/edgetpu` and holds it; that is the boot's one power-up.
Do **not** run the DBA harness in this boot.

### 3.3 Probe code 6 and read the firmware log

```sh
D=/sys/kernel/debug/edgetpu/janeiro
# control: the door answers
tools/phone-ssh "printf '11\n' > $D/kci_send; sleep 1; cat $D/kci_last"
# 1) no payload (the handler sees a zeroed 16-byte descriptor)
tools/phone-ssh "printf '6\n' > $D/kci_send; sleep 1; cat $D/kci_last; \
  dmesg | grep -iE 'setup|scratch|kci' | tail -20"
# 2) a mapped 64 KiB scratch, with a one-entry {addr,size,0} list copied in
tools/phone-ssh "printf '65536\n' > $D/kci_scratch; sleep 1; \
  dmesg | grep kci_scratch | tail -1"
# read the tpu_addr from that line, then on the laptop:
A=0x........   # the tpu_addr from kci_scratch
python3 - "$A" <<'PY'
import struct, sys
addr=int(sys.argv[1],16)
open('/tmp/kci-setup.bin','wb').write(struct.pack('<QII',addr,65536,0))
PY
tools/phone-ssh "cat > /tmp/kci-setup.bin" < /tmp/kci-setup.bin
tools/phone-ssh "cat /tmp/kci-setup.bin > $D/kci_payload; printf '1\n' > $D/kci_dma; \
  printf '6\n' > $D/kci_send; sleep 1; cat $D/kci_last; \
  dmesg | grep -iE 'setup|scratch' | tail -10"
```

Then, only if the door still answers and nothing reset, repeat with:
- `{u32 count=1, u32 0, u64 addr, u32 size}` (20 bytes),
- a two-entry 32-byte vector,
- `{u64 addr, u64 size}` and `{u64 size, u64 addr}` as controls.

**Rev 79:** the consumer accepts a size class of 14-16; the shapes above all
used class 0. Test `{u64 addr, u32 size, u32 class}` with class 14, 15 and 16
before closing code 6 (G0b2/R8).

**Pass:** a new firmware line naming setup or scratch, or `kci_last 0`.
**Stop:** a reset, an oops, or a send that no longer reaches the firmware
(`-EIO`/`-110`). **Rollback:** reboot; the slot is marked.

### 3.4 If G0b passes

A setup accepted through the hold cannot be followed by the DBA runtime in the
same boot (the runtime's open would be the second power-up). The next boot
runs the harness and injects the same KCI setup **from the harness's `open`
hook**, before the runtime's first sync, then reads `viiq` and the gate. That
is G1 in the plan; add a `MODE=kci`/`KCI_SETUP` path to
`tools/tpu-hal-harness.c` and mount `/sys` into the chroot so the debugfs
files are reachable.

### 3.5 If G0b is negative

Go to G0c in the plan: the real GXP/tachyon interop. The stock AP handshake is
`libgxp.so`'s CAPI (`CreateRuntime`, `CreateDevice`, `CreateTpuInteropHandle`,
request submit), not the raw `connect` ioctls of U228. The tachyon service and
`libtachyon_core.so` are the call-order oracle. Attended, on the charger.

## 4. Offline work in parallel (G0a)

The firmware is a raw A32 image: header 0x1000, vector table at file offset
0x1000 (address `0x10001000`, link base `0x10000000`), body to about 0xfd000.
A Ghidra raw-ARM project has been analyzed:

- `logs/tpu/ghidra/MarkEntries.java` marks the vector-table entries.
- `logs/tpu/ghidra/fw.log` is the analysis log.
- The four setup strings are at `0x100efefc`, `0x100f00ac`, `0x100f00fc`,
  `0x100f0138`; they have **no direct 32/64-bit pointer** in the image, so the
  `log_embedded` table stores them indirectly.
- A scan found a 45-entry table of Thumb code pointers at file offset 0x1414
  (`0x10001414`), plus many 12-13 entry tables that look like ARM EHABI unwind
  tables. Mark the 45 Thumb entries (TMode=1) and follow the mailbox IRQ to
  the KCI dispatch.

The goal is the **KCI 6 handler and the scratch-list layout**. Record the
field offsets before building any more payloads.

## 5. Commands (quick reference)

```sh
# phone state (read-only)
tools/phone-ssh --fresh 'uname -r; omamobile-tpu --json; omamobile-tpu --gate'
tools/phone-ssh --fresh 'cat /sys/class/power_supply/max170xx_battery/capacity'
tools/phone-ssh --fresh 'systemctl is-active omamobile-modem; cat /proc/uptime'

# clean reboot (always stop the modem first)
tools/phone-ssh 'pkill -f "[e]dgetpu-run-new"; systemctl stop omamobile-modem'
tools/phone-ssh 'sync; systemctl reboot'

# chroot device view
R=/var/lib/omamobile-tpu/chroot
mountpoint -q "$R/dev" || mount --bind /dev "$R/dev"
ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc

# G0e chain, DBA and NNAPI client (one boot)
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh 'TPU_ROOT='"$R"' NO_DELEGATE=0 NO_HAL=0 HAL_ONLY=1 DBA=1 \
  RUN_UID=0 HAL_PRELOAD=/system/lib64/libpropsshim-gs201.so bash -s' \
  < tools/tpu-tachyon-run
tools/phone-ssh "R=$R TPU_UID=0 TPU_GID=0 \
  PRELOAD='/system/lib64/liblogstderr.so /vendor/lib64/libnometrics.so' \
  /root/tpu-exec.py run /root/tpu-nnapi"

# U454: element +12 and the KCI map (held boot; read-only)
D=/sys/kernel/debug/edgetpu/janeiro
tools/phone-ssh 'head -c 16 /dev/zero > /tmp/z16; cat /tmp/z16 > \
  /sys/kernel/debug/edgetpu/janeiro/kci_payload'
# 0,15,16,17,18,20,22..31: 20 -> 0, 17/18/23/28..31 -> 12, 25/26/27 -> 9
for c in 0 15 16 17 18 20 22 23 24 25 26 27 28 29 30 31; do
  tools/phone-ssh "printf '$c\n' > $D/kci_send; cat $D/kci_last"
done
tools/phone-ssh "printf '65536\n' > $D/kci_scratch; printf '20\n' > \
  $D/kci_send; cat $D/kci_last; hexdump -C $D/kci_result | head -3"
# +12 is reserved: e12sweep 1..200 answers 0x9/0x14140000, not the gate
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "R=$R TPU_UID=0 TPU_GID=0 TPU_TIMEOUT=90 \
  PRELOAD='/system/lib64/libnosid.so /system/lib64/liblogstderr.so \
  /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so' \
  /root/tpu-exec.py run /root/edgetpu-run-new e12sweep /root/setup-hal-128.bin"
# phase D/E of gate2 were not reached in 120 s; run them alone before judging

# harness rebuild (laptop, pinned clang)
CL=$HOME/.cache/omamobile/toolchain/clang-r596125/bin/clang
"$CL" --target=aarch64-linux-android30 -DPROBE_AS_SO -shared -fPIC \
  -nostdlib -fuse-ld=lld -o out/tpu-client/libhalharness.so \
  tools/tpu-hal-harness.c
tools/phone-ssh "cat > $R/system/lib64/libhalharness.so" \
  < out/tpu-client/libhalharness.so
```

## 6. Do not repeat

- **Do not read `0x1610cc` as the firmware setup.** It is `VirtualDevice::Setup`
  (sync). `0x160df4` is a fatal-error formatter (U440).
- **Do not run the DBA factory from the preload constructor.** It holds
  `g_dl_mutex`; use `MODE=cthread` and `TPU_WAIT=1` (U427).
- **Do not skip init `t[1]` before the factory `t[2]`** (U423).
- **Do not read `mailbox_attached` as setup** (U428); it is the VII mailbox.
- **Do not retry** `entry[1]` (U405), the element-code sweep (U273), the
  KCI 15/16 payload sweeps (U376-U380), or the refuted KCI-6 struct layouts
  (U266). G0b's shapes are new only because the firmware log is watched.
- **Do not blame** Perfetto, the pthread interposers or `libcutils` (U426);
  the linker lock was the block.
- **Do not expect a stock read/write fop** (U431); the fops match.
- **Do not run a second device client in one boot**; reboot.
- **Do not `rmmod`/`insmod` `janeiro`**; replace and reboot (U382).
- **Do not use `tests/packages` as a TPU signal** (U401 is environmental).
- **Do not claim G0 passed.** U400 is a partial capture on a `user` build.

- **Do not call the DBA the setup producer.** Its `VirtualDevice::Setup` is
  the sync; the `error_code=9` lines are the HAL's, not the DBA's (U451).
- **Do not hold the GXP map while a HAL creates its VD.** The GXP's VD 1
  conflicts; the HAL returns 2 before its sync, and releasing the map reset
  the phone (U444/U451).
- **Do not run the DBA without `libdbaserve.so`.** A zero-length file killed
  it; the repo's build is `out/tpu-client/libdbaserve.so` and the chain copies
  it (U447).
- **Do not read the HAL's error 9 as a transport failure.** The sync is sent;
  the firmware refuses it because the one-time setup has not run (U451).
- **Do not blame the NNAPI runtime for the HAL service wait.** The client
  waits for `IDevice/default`; the HAL's instance is `google-edgetpu` (U451).
- **Do not expect a readable `/vendor/bin/vndservicemanager` or a libbinder
  driver patch to move the app service off `/dev/binder`.** It stays there
  (U451).
- **The app service needs the system libraries first and the real
  `libselinux`** (`TPU_LP`/`APP_PRELOAD` in the chain, U445).
- **Do not run the app service as root on `/dev/vndbinder`.** Its system
  libbinder speaks SYST; the vendor manager (vendor libbinder) speaks VNDR and
  returns -129. Keep it at uid 1000 on `/dev/binder` (U452).
- **Do not start the vendor servicemanager without
  `/vendor/lib64/libbinder.so` preloaded.** The launcher's default path reaches
  `/system_ext` and the tethering APEX first; the preload is what made U421's
  tachyon registration work (U452).
- **Do not use the old 0x14d9a24/0x14e0380 Ghidra addresses.** The CP3A
  `SetupFirmware` is `FUN_01432154` and its per-command sync is
  `FUN_014325b4`, found from the log strings (U452).
- **U453: do not put the app service on the vendor domain or run the delegate
  vendor-first.** The system `libsensor.so` needs the system libbinder's
  `IPermissionController`, so a vendor-domain app service does not link; the
  services are on `/dev/binder` (U452), so the delegate must use
  `TPU_LP="$SYS_LP"` or its `IEdgeTpuAppService` lookup fails with status 13.
- **U453: the app-service patch is `0x8414: 97ffff33 -> f9000bff` and
  `0x841c: b4000394 -> 14000004`.** `f90007ff` is the wrong encoding (stores
  at `[sp,#8]`, garbage status, abort in `AStatus_delete`). The patched
  binary is bring-up only; the original is `642bce25...`.
- **U454: do not sweep element `+12` again.** It is a reserved field; 1..200
  answer `0x9 / 0x14140000`, not a type. The `E12=0x35614856` result never
  happened (the pushed `edgetpu-run-new` predates E12); rebuild the tool
  before trusting an env knob.
- **U454: KCI 20 is not the setup.** It returns 0 and writes a zero
  `kci_result`, logs nothing, and a VII element after it still gates. 17/18
  and 23/28-31 are UNIMPLEMENTED; 25/26/27 are FAILED_PRECONDITION even with
  the type-5 payload and a 64 KiB scratch, so they are gated consumers, not
  the producer.
- **U454: do not use `0x30a1` as the log-table anchor.** No `movw`/`mov`
  immediate carries it in either mode; the string table needs a different
  anchor.
- **U454: do not blame `getDspFd` for `hal_ == nullptr`.** The app service's
  `getDspFd` is a stub at `0x8580`, but the NN service's connector has no
  `GetDspFd`; `/dev/gxp` is present on the held boot. The abort is the NN
  service's own `hal_`/`IDevice` path.
- **U454: the real A17 NN service is a sync sender.** It sends the same
  128-byte type-5 command and gates; do not expect `prepareModel` to open the
  gate by itself.
- **U455: never send an element with an unmapped payload iova.** The firmware
dereferences it before the gate; `0xdeadbee000` gave a Data Abort, a non-fatal
then unrecoverable crash and a watchdog firmware reload. `G2C=0` keeps the
old phase C out of a run.
- **U455: element `+8 = 5` does not bypass the gate, and the 32-field
`cmdsweep` flatbuffer still reads type 0.** The gate type is parsed from the
payload; the captured payload is type 0. Do not repeat either sweep.
- **U455: the setup consumer is `FUN_100bd9b8`.** `this+0x159` clear returns
9; set consumes the global scratches at `this+0x214+0x148` (size class
`0xe..0x10`). Find the writer of `+0x159`/`+0x158`; do not guess another
payload first.

- **Rev 79: the real OPEN_DEVICE is not the producer.** It is sent with
  `first_open=1` and returns 0; the gate remains. Do not test the open path.
- **Rev 79: tracefs is `/sys/kernel/tracing`**, not
  `/sys/kernel/debug/tracing`; the driver prints the OPEN_DEVICE args.
- **Rev 80: KCI 6 is closed.** Class 0 and 14-16 all answer 14
  (UNAVAILABLE); `kci_result` is the payload echo. Do not send it again.

## 7. Safety and privacy

- Only `boot_b`, `init_boot_b`, `vendor_boot_b`, `vendor_kernel_boot_b`,
  `dtbo_b` and `userdata` are ours, through the named tools. Never touch
  bootloader, radio, `devinfo`, `persist`, `efs*`, `modem*`, `vbmeta`; never
  slot A or `--set-active` without the owner.
- Never weaken the storage guard; never mount Android partitions read-write.
- Stop the modem before a reboot/`push`; `systemctl reboot` is the clean way.
- The NV backups, the stock capture, the factory image, the vendor chroot and
  the extracted HALs are private: never commit, paste or copy them. No serial,
  IMEI, MAC or SSID in public copy.
- The 50 % charge limit stays. Announce display/brightness/haptics/shell
  restarts and reboots before running them.
- **Announce the phone's screen and feel**: a reboot takes the screen; the
  hold leaves it on.

## 8. Files

- `device/cheetah/TPU-PLAN.md`: rev 77, the plan of record (G0a-G3, G0f).
- `device/cheetah/TPU-STATUS.md`: U455 at the top, the live status.
- `device/cheetah/TPU-HISTORY.md`: the full log; U455 at the top.
- `tools/tpu-nnapi.c`: the bionic NNAPI client.
- `out/tpu-client/libdbaserve.so`, `out/neuralnetworks/libneuralnetworks.so`:
  the DBA serving shim and the NNAPI runtime (private).
- `device/cheetah/TPU-STOCK-ORACLE.md`: the owner-gated capture.
- `tools/tpu-hal-harness.c`: the in-process DBA harness (`cthread`, `dev`,
  `create`, `census`, `entry`).
- `tools/edgetpu-run.c`: the chroot runner (`TPU_WAIT=1`).
- `tools/tpu-tachyon-run`, `tools/tpu-chain-exec.sh`: the vendor chain.
- `tools/gxp-tpu-connect.c`: the raw GXP handshake (U228).
- `logs/tpu/fw/edgetpu-janeiro.fw`: the A17 firmware (private).
- `logs/tpu/ghidra/`: the raw-ARM and runtime Ghidra scripts/logs (private).
- `out/tpu-client/libdarwinn_dba_hal_runtime.so`: the DBA runtime (private).
- `/var/lib/omamobile-tpu/chroot`: the CP3A vendor chroot (private).
- `~/omamobile-kernel/wt-tpu-stable`, `out-tpu-stable`: the kernel and builds.
