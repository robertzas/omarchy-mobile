<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-14, rev 68): **the in-process DBA HAL opens the device, and the
runtime's own TPU fd is now mapped into the GXP firmware from inside the
harness (U435-U437), but the firmware's one-time setup still has no producer
we can reach.** With U434's metrics shim preloaded, `t[4]` returns `rc=13`,
the driver logs `finalize` / `OPEN_DEVICE ret 0` / `mailbox_attached 1`, and
the mapper spawned from the harness's `open` hook does `ALLOCATE_VD` /
`GXP_MAP_TPU_MBX_QUEUE` / wake on the runtime's fd (`fget()` works) while the
create is still inside `t[4]` (U437). Core 0 comes up, and with each TPU mmap
stalled 1 s the core had about six seconds with the mapped queues before the
runtime's 48-byte type-0 element; the firmware still refused it with "Setup
is not done yet" (U439). A core pre-start before the create is impossible: a
GXP VD allocation fails while the TPU is off, and the runtime's open is the
boot's one power-up (U438). The GXP core start alone (U223/U225), the map
alone (U437) and the map with time (U439) are closed as setup producers. The
remaining routes are the runtime's own setup sender at `0x1610cc` (gated on
`this+0x198`, callers `0x160dd8`/`0x162a20`) and the stock boot oracle
(`TPU-STOCK-ORACLE.md`), which needs the owner's slot-A boot.** No model has
run and no inference is claimed.
Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B (marked
successful, U416), CP3A firmware `b7dc1f6a…` (1,039,168 B) and the CP3A HAL
(33,448,672 B). U427 found and removed the wall that had held the DBA route
since U423: the harness ran the factory from an `LD_PRELOAD` constructor, and
bionic's linker holds `g_dl_mutex` throughout `soinfo::call_constructors`, so
the factory's workers waited for the lock the constructor thread held. Running
the flow on a spawned thread returns the factory (`entry -1 rc=0`, a HAL
object). U428 then called the table's device-create shim `t[4]`, which reaches
`finalize`, `OPEN_DEVICE ret 0` and `mailbox_attached 1`; it blocks while the
runtime holds the firmware wakelock, and no VII setup follows. The runtime
contains the setup code (`Hal::CreatePredictor`, `firmware_setup_done_`,
`Firmware setup failed…`), so the next step is the stock service's table
call order and the runtime's setup sender at `0x1610cc`, not another
transport.

The TPU's transport is alive (U407), the GXP core runs on the stable kernel
(U414), and the Tachyon/GXP chain is up (U422); the map/wake are no longer
reset-class on a marked slot (U417-U420). The Tachyon/GXP route remains the
fallback if the DBA runtime cannot send the setup.

## 0. How this plan runs

- **One change per boot.** A new code, options or method is tested alone, with
  the result named before the next boot.
- **One TPU power-up per boot.** The first `/dev/edgetpu` opener powers the
  island; a second open wedges the PSM (U381). The DBA factory + device create
  spend the boot's power-up; reboot before the next device client.
- **The firmware's own log is the oracle.** A VII attempt is answered by
  `Setup is not done yet … type 0` (`0xf000009`) or by a different line. A KCI
  answer or `mailbox_attached` alone is not the signal.
- **Evidence, not narrative.** Every claim names a U-record, a file line or a
  command output; the logs live in `logs/tpu/` (private).
- **No blind sweeps.** The element-code, KCI 15/16 and scalar sweeps are
  exhausted (U273-U277, U375-U380); a new call needs a measured string, a
  caller and a bounded hypothesis.
- **Owner gates.** Slot A, `--set-active`, every flash and every
  bootloader/radio/`devinfo`/`persist`/`efs*`/`modem*`/`vbmeta` write are
  per-step human gates (AGENTS.md §1). This session's authorization covers
  reboots, slot-B `push`, the firmware path under
  `/usr/lib/firmware/updates/`, and the private vendor chroot. It does not
  cover a fastboot write or slot A.
- **Containment.** Userspace experiments run in the vendor chroot as their own
  process; a `timeout` bounds every call that can hang. The chroot's `/dev` is
  bind-mounted and `/dev/edgetpu -> janeiro`; `/proc` is mounted when a test
  needs `map_base`.

## 1. Target and the stacks

The goal is a real model on the Pixel 7 Pro's Edge TPU under Omarchy Mobile,
then a product path (`omamobile-tpu`) that can prove it and a package that
ships it.

```
model (TFLite / Edge TPU delegate / stock HAL)
        |  create device, map buffers, register graph, invoke
        v
mainline drivers/edgetpu (janeiro.ko)  <-- the shipped driver loads the firmware
        |  /dev/janeiro (505:0)              but does not send the VII setup
        v
GSA / Trusty loads the A32; firmware edgetpu-janeiro.fw
        v
Janeiro TPU (gs201), one power-up per boot
```

There are three userspace stacks to test against the same firmware:

| Stack | Library / firmware | What it does now |
| --- | --- | --- |
| CP2A, older | `libdarwinn_hal.so` 37,089,408 B, firmware 985,344 B | sends one legacy code-0 element; the firmware gates it (U404) |
| CP3A, current | `libdarwinn_hal.so` 33,448,672 B, firmware 1,039,168 B | creates a VII group, finalizes, sends no element, blocks (U408) |
| DBA runtime, in-process | `libdarwinn_dba_hal_runtime.so` 3,785,000 B + the CP3A firmware | factory returns a HAL; `t[4]` device create reaches `mailbox_attached`; setup wakelock-gated (U427/U428) |

The stock Android stack on slot A is the behavioural oracle:
`libdarwinn_hal.so`, `libedgetpu_util.so`, the AIDL NNAPI service, the app
service and the logging service. The G0 capture is partial (U400).

## 2. Established facts

### 2.1 Transport (proven)

- The CP3A firmware loads through GSA/Trusty and powers up on our kernel:
  `power-up ok`, `loaded prod firmware (1.0 925724637)`, KCI 11 -> 0,
  `fw_info=b7dc1f6a0000000003000000dd6f2d37` (U407).
- `EDGETPU_CREATE_GROUP` (`0x4014ed06`), event registration (`0x4008ed05`) and
  finalize (`0xed08`) return 0; `OPEN_DEVICE ret 0`, `mailbox_attached 1`
  (U404, U408, U428).
- The stock HAL is reachable in the chroot; `/dev` must be bind-mounted and
  `/dev/edgetpu`/`-soc` must point at `janeiro`.
- The GXP side runs (U414): the vendor `gxp.ko` built for this release loads,
  `/dev/gxp` exists, and `gxp_fw_core0` starts core 0 (`Core 0 is alive!`,
  `TOP access from core 0 successful!`). The module is per-boot.
- Slot B is marked successful (U416: `01 06 00 00`), so a reset returns to B.

### 2.2 The gate (proven)

- Every VII element from userspace before setup is refused with
  `Setup is not done yet received a command of type 0` (`0xf000009`), before
  the parser; element code, class byte, scalar fields, flatbuffer shape and
  payload are refuted as selectors (U117, U273, U277, U375-U380).
- Therefore setup does not arrive as an ordinary VII element and no AP-side
  element can pass the gate.

### 2.3 What is not the setup (refuted)

- KCI codes 0-14, 19, 21 (U336); KCI 15/16 are A17-only and reject host-built
  elements (U370-U380); KCI 6 is power mitigation (U349-U352); KCI 8 is
  UNIMPLEMENTED (U373).
- The CP2A HAL's entry[3] sends the legacy code-0 element and gates (U404).
- The CP3A HAL's entry[3] sends nothing and blocks (U408); `entry[1]` hangs
  without `/dev` and is not the producer (U405).
- The shipped `janeiro.ko` has no setup sender: `mobile_firmware_setup_buffer`
  is the image load (U410).
- The stock CP3A driver's fops match ours (U431): open/mmap/release/ioctl
  only, no read/write; the runtime's failed `read` is not a missing stock
  interface.
- Preloading `libcutils.so` and removing the pthread interposers did not
  change the DBA block; Perfetto was not the holder (U426).
- The DBA factory alone does not send the setup (U427); `mailbox_attached` is
  the VII mailbox, not the firmware setup (U428).

### 2.4 The in-process DBA route (new, U427/U428)

- `start()` in `tools/tpu-hal-harness.c` is an `LD_PRELOAD` constructor; the
  linker holds `g_dl_mutex` during `soinfo::call_constructors`. The factory's
  worker threads waited on `__dl_g_dl_mutex` (runtime `0xffff9b271b90`, owner
  word `0xb80f` = the main tid 47119) while the constructor thread waited on
  the factory's condition variable. `MODE=cthread` spawns the flow on a thread
  and returns from the constructor; `edgetpu-run`'s `main` holds the process
  with `TPU_WAIT=1`.
- `GetDarwinnHalFunctions` (0xf772c) returns a table at `0x393cb8`:
  `t[0]=2`, `t[1]=0xf7738` (init), `t[2]=0xf7764` (factory), `t[3]=0xf78dc`
  (one-arg destroy), `t[4]=0xf7900` and `t[5]=0xf7a4c` (device create; HAL,
  two 0x18-byte option structs, out pointer), then `t[6]=0xf7b98`,
  `t[7]=0xf7c70`, `t[8]=0xf7f5c` … `t[15]=0xf8868`.
- The factory's options are `{1, 1, "/dev/edgetpu"}`; the service path is
  `n == -1` (16-byte options plus callback/context), not `n == 2`.
- `t[4]` with `{1,1,"/dev/edgetpu"}` and a zeroed second struct reaches
  `finalize: detachable 1 wakelock 1`, `OPEN_DEVICE: mailbox_map 0x2 …`,
  `OPEN_DEVICE ret 0`, `finalize: kci_finalized ret 0`,
  `mailbox_attached 1`, then blocks before returning. `viiq` shows
  `group vcid=1 … entries=768` with the firmware-info reply in slot 0.
- The harness log carries `runtime wakelock on fd 12: 0`; the runtime's strings
  contain `Hal::CreatePredictor`, `Hal::ImportMappableFileForPrecompiledModel`,
  `Firmware setup failed for commands[%d]…` (0x58b1f) and the CHECK
  `firmware_wakelock_manager_->RegisterCallbackPair( … firmware_setup_done_ =
  false …) is OK` (0x6f80e). The setup producer is in this runtime and is
  gated on the firmware wakelock.
- U429/U431: `t[4]` and `t[5]` both block in `0xf988c`, which takes
  `absl::Mutex::Lock` on `this+0x58` and then does an `absl::flat_hash_map`
  lookup; another runtime thread holds the mutex. The runtime's setup sender
  is `0x1610cc` (callers `0x160dd8`/`0x162a20`; gate byte `this+0x198`; the
  failure log `0x58b1f` is at `0x161528`). The stock dba-service calls
  `table[2]` with a real callback (`0x8d10` → `0x9360`), registers a lazy
  binder service and joins the pool; the device create is a later client
  call (U432). The harness passes `harness_cb` (which only logs) and calls `t[4]`
  immediately, so the next test waits for the factory callback (or a bounded
  delay) first.

### 2.5 Open

- **D1: which call sends the setup?** The device create holds the wakelock; the
  `firmware_setup_done_` callback clears the flag on release. Candidates: the
  `t[5]` device-create variant, a wakelock-release shim, or
  `Hal::CreatePredictor` / `Hal::ImportMappableFileForPrecompiledModel`.
  Offline xrefs of 0x58b1f and 0x6f80e, and of the `CreatePredictor` strings
  (0x70920/0x70aba), give the caller and the argument it waits for.
- **D2: what does the factory's virtual slot 4/5 call do?** The factory calls
  `vtable[4]` or `vtable[5]` on the object at `[sp+0x50]` before returning; the
  object is a temporary, and the call's result is ignored. Name it before
  treating it as setup.
- **D3: the full 48-byte command and the rspq.** `viiq` reads 32-byte slots;
  the element is 48 bytes; slot 0 is the firmware-info reply.
- **D4: inference.** Nothing has been registered or invoked; no model output.

## 3. Program

Each step has a command, an expectation, a stop condition and a rollback.
Read-only steps come first.

### P0: baseline (done)

`omamobile-tpu --gate` -> `ok`, `spent:false`, battery at the 50 % limit,
charger online, modem stopped before every reboot. The CP3A firmware is
installed with `…fw.cp2a` beside it; the chroot's CP2A libs are `.cp2a`.

### P1: provenance and the pair (done, U406-U408)

The CP3A factory's files and firmware were extracted and installed; the matched
HAL still sends nothing. The wall is not a pair mismatch.

### P2: the shipped driver (closed, U409-U410)

`janeiro.ko` has no setup sender. Do not rebuild this hypothesis.

### P3: the CP3A HAL's setup path (open, the 37 MB HAL)

The 33 MB HAL contains `Firmware setup failed for commands…` (file offset
`0x1a098e` in the CP2A HAL; the CP3A string is at `0x4b8c71`). Its caller is a
path the harness has not reached; the DBA runtime contains the same code. If
the in-process route D3 fails, return here with the same xref method.

### P3b: the in-process DBA route (the lead)

**Why:** the factory and device create now run with no binder and reach the
driver; the runtime contains the setup code and the wakelock gate.

- **D1 (done, U427):** the factory returns `entry -1 rc=0` and a HAL object.
- **D2 (done, U428):** `t[4]` reaches `finalize`, `OPEN_DEVICE ret 0`,
  `mailbox_attached 1`; the process blocks.
- **D3 (done, U431):** the setup sender is `0x1610cc` (callers
  `0x160dd8`/`0x162a20`); `t[4]` and `t[5]` both block in `0xf988c`, which
  takes `absl::Mutex::Lock` on `this+0x58` before the registry lookup;
  `Hal::CreatePredictor` is typeinfo, not the sender.
- **D3b (done, U432):** the stock dba-service calls `table[2]` with a real
  callback (`0x8d10` → `0x9360`), registers a lazy binder service and
  joins the pool; the device create is a later client call. The NNAPI
  service calls `table[1]`, `table[3]` and `table[2]`; `t[2]` is the factory.
- **D3c (done, U433):** the 3 s wait logged `cbwait seen=0`; the factory
  returned on a fresh boot and `t[4]` still blocked after
  `mailbox_attached`, so the wait does not release the `0xf988c` mutex.
- **D3d (next):** read the stock app service's `t[4]`/`t[5]` call site for
  the second option struct's contents, and name the runtime thread that
  holds `this+0x58`.
- **D4 (one fresh boot):** run the factory, then `t[4]` with the stock
  app service's second option struct; hold the process; read `viiq`, dmesg
  and the gate.
  **Pass:** a new firmware line (not the gate), a VII element, or a
  `firmware_setup_done_` transition. **Stop:** a reset, a second power-up, an
  oops, or the same block after 15 s. **Rollback:** reboot.
- **D5:** graph/predictor registration, then a model.

### P4: the Tachyon/GXP fallback

The chain is up (U422): one system servicemanager on `/dev/binder`, the vendor
servicemanager with `LD_PRELOAD=/vendor/lib64/libbinder.so` on `/dev/vndbinder`,
the CP3A app service V3, tachyon, the vendor service. The GXP core 0 runs
(U414). The remaining reset-class step is the TPU+GXP map with the wake; do it
only attended, on the charger, with slot B marked. The oracle is a VII
element or a new firmware line, not `mailbox_attached`.

### P5: first inference

With setup done, run a small TPU-compiled model through the stock delegate or
the DBA client, then `tools/tpu-acceptance` / `tools/tpu-exec.py`. Record the
model hash, tensor counts, the CPU reference and `uname -r`. Only a real
inference writes `/var/lib/omamobile/tpu-setup-proven`.

### P6: product and docs

`omamobile-tpu` keeps claiming no setup until the marker exists; add the
inference check to the package test against a fake door. Update
`TPU-STATUS.md`, `TPU-HISTORY.md`, this plan, `prompt.md`, the package version
and `docs/DEVICES.md`; run `tools/pr-check`; no identifiers or vendor blobs.

## 4. Gated runbook

**R0 (read-only).** `omamobile-tpu --gate --json`; battery; charger; modem;
`/dev/janeiro`; the chroot's HAL sha256. Stop if the gate is not `ok` or
`spent:true`.

**R1 (build and push the harness).** Laptop, pinned clang:

```sh
CL=$HOME/.cache/omamobile/toolchain/clang-r596125/bin/clang
"$CL" --target=aarch64-linux-android30 -DPROBE_AS_SO -shared -fPIC \
  -nostdlib -fuse-ld=lld -o out/tpu-client/libhalharness.so \
  tools/tpu-hal-harness.c
C=out/vendor-chroot-edgetpu/root
"$CL" --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
  -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
  -o out/tpu-client/edgetpu-run-new tools/edgetpu-run.c \
  -L"$C/apex/com.android.runtime/lib64/bionic" -L"$C/system/lib64" \
  -L"$C/vendor/lib64" -llog -lc -lm -ldl -ledgetpu_util -ldarwinn_hal
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "cat > $R/system/lib64/libhalharness.so" \
  < out/tpu-client/libhalharness.so
tools/phone-ssh "cat > $R/vendor/bin/edgetpu-run-new && chmod 755 $R/vendor/bin/edgetpu-run-new" \
  < out/tpu-client/edgetpu-run-new
```

**R2 (fresh boot + factory).** Reboot cleanly (stop the modem first); verify
`uname -r`, `gate: ok`, `spent:false`. Mount the chroot's `/dev` and point
`/dev/edgetpu` at `janeiro`. Then:

```sh
printf 'cthread' > "$R/tmp/tpu-mode"; touch "$R/tmp/tpu-noalarm"
setsid sh -c "MODE=cthread TPU_WAIT=1 \
  LD_PRELOAD=/system/lib64/libhalharness.so \
  exec chroot $R /vendor/bin/edgetpu-run-new >/var/tmp/h1.log 2>&1" &
sleep 8; grep -aE 'entry|table:|vtable|hal=|thread' /var/tmp/h1.log
```

**Pass:** `entry -1 rc=0` and the HAL object. **Stop:** the old futex block or
a reset.

**R3 (device create, one boot).** With `/proc` mounted if `map_base` is needed:

```sh
printf 'dev' > "$R/tmp/tpu-mode"; printf '1' > "$R/tmp/tpu-hold"
setsid sh -c "MODE=dev TPU_WAIT=1 \
  LD_PRELOAD=/system/lib64/libhalharness.so \
  exec chroot $R /vendor/bin/edgetpu-run-new >/var/tmp/h2.log 2>&1" &
sleep 8
grep -aE 'dev:|entry|vtable|runtime wakelock' /var/tmp/h2.log
cat /sys/kernel/debug/edgetpu/janeiro/viiq
dmesg | grep -iE 'janeiro|finalize|OPEN_DEVICE|setup' | tail -20
omamobile-tpu --json
```

**Pass (U428):** `finalize`, `OPEN_DEVICE ret 0`, `mailbox_attached 1`, a
`viiq` group. **Stop:** the same block after 15 s (expected until D3), a
reset or a second power-up. **Rollback:** reboot; the slot is marked.

**R4 (the setup attempt, one boot).** D3 decides the one call: `t[5]`, a
wakelock-release shim, or `Hal::CreatePredictor`. Change only that call; run
one device client; read `viiq`, dmesg, the harness log and the gate. **Pass:**
a new firmware line or VII element. **Stop/rollback:** reboot.

**R5 (inference).** Delegate on a small model; compare with the CPU reference;
record `uname -r`, the date, the model hash and the tensors.

## 5. Decisions and do-not-repeat

- **U427: never run the DBA factory from the preload constructor.** It holds
  `g_dl_mutex` and the workers deadlock. `MODE=cthread` is the fix; keep the
  thread and `TPU_WAIT=1`.
- **U423: call init (t[1]) before the factory (t[2]).**
- **U426: preloading `libcutils.so` was not the fix;** the linker lock was.
- **U428: `mailbox_attached` is not setup,** and `t[4]` holds the firmware
  wakelock; the setup is deferred. `MODE=create` is the service's `n == -1`
  path; do not guard on `n == 2`.
- **One power-up, never `rmmod`/`insmod` `janeiro`** (U381/U382). Replace the
  module and reboot.
- **Slot B is marked (U416),** so a reset returns to B; still keep resets few
  and run one change per boot.
- **The 50 % charge limit stays.** The modem is stopped before every reboot.
- **Do not claim G0 passed.** U400 is a partial capture on a `user` build.
- **Document every negative.** A refuted hypothesis is progress.

## 6. References

- [TPU-STATUS.md](TPU-STATUS.md): U427-U428 at the top, the live status.
- [TPU-HISTORY.md](TPU-HISTORY.md): the full U-log.
- [TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md): the stock capture runbook.
- `prompt.md`: the handoff with commands, paths and the current state.
- `tools/tpu-hal-harness.c`: the in-process DBA harness (`cthread`, `dev`,
  `create`, `census`, `entry`).
- `tools/edgetpu-run.c`: the chroot runner (`TPU_WAIT=1` holds the process).
- `tools/tpu-check`, `tools/tpu-status`: read-only checks.
- `out/tpu-client/libdarwinn_dba_hal_runtime.so`: the DBA runtime (private).
- `logs/tpu/20261114-cthread-success.log`, `…-dev-t4.log`: the U427/U428
  evidence (private).
- `~/omamobile-kernel/wt-tpu-stable`, `out-tpu-stable`: the kernel and builds.
- `/var/lib/omamobile-tpu/chroot`: the CP3A vendor chroot (private).
