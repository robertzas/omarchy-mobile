<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-14, rev 61): **transport alive; the one-time firmware setup is
still the wall, and rev 61 moved the wall's location.** No model has run and no
inference is claimed. Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`
(`kernel-2026.11.13` + the TPU series + read-only `viiq`), slot B. The phone now
runs the **CP3A pair**: firmware `b7dc1f6a0000000003000000dd6f2d37`
(1,039,168 B, sha256 `7ea9100f…`) and the CP3A vendor HAL (33,448,672 B). It
powers up cleanly (`power-up ok`, `spent:false`, KCI 11 -> 0). The matched CP3A
HAL creates a VII group and then **blocks without submitting a single VII
element** (U408), so no AP-side HAL sends the setup on A17. Rev 61's lead is
that the **shipped kernel driver sends it at firmware load** (P2), and the
fallback is the GXP/Tachyon path (P4).

Rev 60's evidence ledger (U400-U404) stands in [TPU-STATUS.md](TPU-STATUS.md);
the full experiment log and the archived rev 50 are in
[TPU-HISTORY.md](TPU-HISTORY.md). Rev 61 is the compact forward plan.

## 0. How this plan runs

- **One change per boot.** A payload, element, firmware or HAL is tested alone.
  The CP3A pair (U407/U408) was the one deliberate exception: a firmware and its
  HAL are one object, and each was still measured separately (firmware: gate
  only; HAL: device test).
- **One TPU power-up per boot.** The first `/dev/edgetpu` opener powers the
  island; a second open wedges the PSM (U381). A device test ends in a reboot.
- **The firmware's own log is the oracle.** A VII attempt is answered by the
  setup gate (`Setup is not done yet … type 0`, `0xf000009`) or by a different
  line. A different line is the signal; a KCI answer alone is not.
- **Evidence, not narrative.** Every claim names a U-record, a file line or a
  command output.
- **No blind sweeps.** A new code, offset or payload needs a measured fact, a
  bounded set and a stated hypothesis. The KCI 15/16 and element-code axes are
  exhausted; do not reopen them.
- **Owner gates.** Slot A, `--set-active`, every flash, and any
  bootloader/radio/`devinfo`/`persist`/`efs*`/`modem*`/`vbmeta` write are
  per-step human gates (AGENTS.md §1). This session's owner authorization
  covers reboots, slot-B `push`, the firmware path under
  `/usr/lib/firmware/updates/`, and the private vendor chroot. It does not
  cover a fastboot write or slot A.
- **Containment.** Userspace experiments run in the vendor chroot as their own
  process; a `timeout` bounds every call that can hang. The chroot's `/dev` is
  bind-mounted and `/dev/edgetpu -> janeiro`.

## 1. Target and the two stacks

The goal is a real model on the Pixel 7 Pro's Edge TPU under Omarchy Mobile,
then a product path (`omamobile-tpu`) that can prove it and a package that
ships it.

```
userspace model (TFLite/Edge TPU delegate, or stock HAL)
        |  VII: create group, map buffers, register graph, invoke
        v
mainline drivers/edgetpu (janeiro.ko)      <-- P2: does the shipped driver
        |  /dev/janeiro (505:0)                send the setup here?
        v
GSA / Trusty loads the A32; firmware edgetpu-janeiro.fw
        v
Janeiro TPU (gs201), one power-up per boot
```

There are **two shipped stacks**, and rev 61 finally separates them:

| Stack | Firmware | HAL | What it does |
| --- | --- | --- | --- |
| CP2A (older, "pre-Tachyon") | 985,344 B, sha256 `145993a4…` (the file rev 60 ran) | 37,089,408 B `libdarwinn_hal.so` | HAL submits one legacy element (code 0, 128-byte flatbuffer with a 512 KiB scratch); firmware gates it |
| CP3A (current, "Tachyon") | 1,039,168 B, sha256 `7ea9100f…` | 33,448,672 B `libdarwinn_hal.so` | HAL creates a group, finalizes, then **waits**; sends no VII element |

The vendor chroot's `SOURCE` file names the CP2A build; its HAL is that pair.
The CP3A files come from the owner's own CP3A factory image
(`~/omamobile-kernel/downloads/cheetah-cp3a.261005.002.a1-factory-5b5b06ad.zip`)
and are installed on the phone with `.cp2a` backups beside them.

The stock Android stack on slot A is the behavioural oracle:
`libdarwinn_hal.so`, `libedgetpu_util.so`, the AIDL NNAPI service
(`android.hardware.neuralnetworks@service-darwinn-aidl`), the app service
(`vendor.google.edgetpu_app_service`) and the logging service. The G0 capture
(U400) is partial: a `user` build denies root, dmesg and vendor files.

## 2. Established facts

### 2.1 Transport (proven)

- The CP3A firmware loads through GSA/Trusty and powers up on our kernel:
  `power-up ok: PSM0_STATUS=0x4b27091 … GSA state=2`, `loaded prod firmware
  (1.0 925724637)`, KCI 11 -> 0 with `fw_info=b7dc1f6a0000000003000000dd6f2d37`
  (U407).
- `EDGETPU_CREATE_GROUP` (`0x4014ed06`), event registration (`0x4008ed05`) and
  finalize (`0xed08`) return 0; `OPEN_DEVICE ret 0`, `mailbox_attached 1`
  (U404, U408).
- The stock HAL is reachable in the chroot; the CP3A table is version 4 with
  `GetDarwinnHalFunctions` at `0x152f9ec` (U408).
- `/dev` must be bind-mounted in the chroot and `/dev/edgetpu`/`-soc` must point
  at `janeiro`; without it entry[3] returns 2 (U404). `entry[1]` hangs even
  with `/dev` present and issues no KCI (U405): it is not the setup producer.
- `viiq` (read-only debugfs) shows a group's command queue while the client is
  alive; empty afterwards is by design.

### 2.2 The gate (proven)

- Every VII element from userspace is refused before parsing with
  `Setup is not done yet received a command of type 0` (`0xf000009`).
- The check is before the parser: varying the element `code` (1, 11, 15, 16,
  18, 21), the payload's class byte (`+0x0a`, 0-255), scalar fields 3..31 and
  the flatbuffer shape all give the same line (U117, U273, U277, U375-380).
- Therefore setup does **not** arrive as an ordinary VII element, and no
  AP-side element can pass the gate. It arrives from outside
  `vii_handler_layer`: the driver, KCI, GSA/Trusty, or the GXP.

### 2.3 What is not the setup (refuted; do not repeat)

- **KCI.** Codes 0-14, 19, 21 are named and none is setup (U336). Codes 15/16
  are A17-only, accept a 64-byte descriptor and reject host-built elements
  (U370-U380); KCI 6 is a power-mitigation request (U349-U352); code 8 is
  UNIMPLEMENTED (U373); usage queries need a 4092-byte descriptor (U389).
- **The element code or a scalar field** as the selector (U117, U273, U277).
- **Public source.** Google's gs101 vendor module and Coral's libedgetpu have no
  producer (U367). The A14 build's `SetupFirmware` sends the obsolete message
  (U55, U80).
- **The HAL's entry[1]** (U405), the **Tachyon core session client**
  (`sendCommand` fills an FMQ but the actor never syncs it, U76; the core needs
  the GXP), and **K2** (a bad descriptor address cannot fault, U392).
- **Entry[3] on the CP2A HAL** sends exactly one legacy element and gates
  (U404); **on the CP3A HAL** it sends nothing and blocks (U408).

### 2.4 Open

- **D1 (the wall): where the one-time setup comes from on the shipped A17
  stack.** Three candidates, in cost order:
  - **H-driver:** the shipped `janeiro.ko` sends a setup VII command at
    firmware load, after `mobile_firmware_setup_buffer` (which only maps the
    image). Test: extract the CP3A `janeiro.ko` from `vendor_dlkm.img`,
    disassemble its load path, and port what it sends. **P2.**
  - **H-hal:** the CP3A HAL sends it later, from a path the harness has not
    reached (its `SetupFirmware` string is still in the 33 MB library). Test:
    find that function's caller and give it what it waits for. **P3.**
  - **H-gxp:** the Tachyon core running on the GXP sets the TPU up over the
    mapped mailbox (`GXP_MAP_TPU_MBX_QUEUE`). Test: the stock 6.1 `gxp` module
    reaches `Core 0 is alive` (U225); the missing piece is the Tachyon service
    (binder) or its firmware. **P4.**
- **D2: the full 48-byte command and the rspq.** `viiq` reads 32-byte slots;
  the element is 48 bytes. The CP3A queue's slot 0 is the fw_info reply.
- **D3: inference.** Nothing has been registered or invoked.

## 3. Program

Each step has a command, an expectation, a stop condition and a rollback.
Read-only steps come first. Risk is per step.

### P0: baseline (done, U405-U408)

`omamobile-tpu --gate` -> `ok`, `spent:false`, battery at the 50 % limit,
charger online, modem stopped before every reboot. The CP3A firmware is
installed with `…fw.cp2a` beside it; the chroot's CP2A libs are `.cp2a`.

### P1: provenance and the pair (done, U406-U408)

- Extract the CP3A factory's vendor files and firmware from the owner's image.
- Record the two stacks in §1; install the CP3A pair; verify `fw_info` changed
  and the gate is still `ok`.
- Result: the matched HAL still sends nothing. The wall is not a pair mismatch.

### P2: the shipped driver's load path (closed, U409-U410)

**Why it was tried:** on the shipped stack the firmware is set up before any
client, so the driver was the natural producer; our
`mobile_firmware_setup_buffer` only loads.

**Result (U410):** the CP3A `janeiro.ko` has no setup sender.
`mobile_firmware_setup_buffer` is the image load itself (GSA auth, the `TPUF`
magic, IOMMU mappings), and no VII scratch/queue write follows it. Do not
rebuild this hypothesis; the only remaining AP-side producer is the
Tachyon/GXP path (P4).

### P3: the CP3A HAL's setup path (if P2 has nothing)

**Why:** the 33 MB HAL still contains `Firmware setup failed for commands…`;
its caller is a path the harness has not reached.

1. Offline: xref the string in the CP3A HAL (file offset `0x1a098e`, `.text` at
   `0x9246a0`) and read the caller; compare with the CP2A builder (U328-U343).
2. On the phone: one boot, one client, call the entry that reaches it with the
   config the AIDL service uses; capture `viiq`, the rspq and the driver's
   payload dump.

**Pass:** a new firmware line (not the gate). **Stop:** a reset or a hang.
**Rollback:** reboot. **Risk:** medium.

### P4: the Tachyon/GXP route (the lead, U411)

Only if P2 and P3 both fail, which they have. The stock 6.1 `gxp` module
reaches `Core 0 is alive` (U216/U217/U225); what is missing is the Tachyon
service (binder) or its firmware. Milestones, each with its own oracle:

- **M1 binderfs and `/proc` in the chroot** (done, U411):
  `mkdir -p /dev/binderfs`, `mount -t binder binder /dev/binderfs`; bind it in;
  `mount -t proc proc $R/proc`. Without `/proc` the tachyon service aborts.
- **M2 servicemanager** (done, U413): the stock `liblog.so` aborts it on the
  stack protector (U32/U37). Two changes made it stay up: NOP the
  `bl __stack_chk_fail` at file offset `0x60d0` in the chroot's `liblog.so`
  (keep `liblog.so.orig`), and preload `libselinuxallow.so` (built with
  `tools/android-selinux-allow.map`) plus `libabortmsg.so` on the host side of
  `chroot`. A replacement `liblog.so` built from `tools/android-log-stderr.c`
  needs the stock versions (`LIBLOG`, `LIBLOG_L/M/O/Q/R`, `LIBLOG_37`,
  `LIBLOG_PRIVATE`, `LIBC`, `LIBC_N`; `libbase` needs `LIBLOG_M`/`LIBLOG_R`,
  `servicemanager` needs `LIBLOG`), and `.symver` cannot give one symbol two
  versions — hence the patch.
- **M3 tachyon registration** (blocked, U413): tachyon runs with no preload
  (U411), but once servicemanager is up it aborts with `Check failed: status ==
  STATUS_OK` — its `addService` returned non-OK. Installing
  `device/cheetah/tpu-vintf-manifest.xml` at `$R/vendor/etc/vintf/manifest.xml`
  (package-scoped `com.google.edgetpu.tachyon`, U40) did not clear it, and
  servicemanager logs no `Found`/`register` line. Next: print the real `AStatus`
  from `AServiceManager_addService` in the lazysvc shim (U71's ambiguity) and
  run servicemanager with `-v`. Oracle: a `Found … in device VINTF manifest`
  line and tachyon staying up.
- **M4 the HAL's service call:** with tachyon registered, the CP3A HAL should
  reach its `SetupFirmware` path. U411's HAL already attaches
  (`mailbox_attached 1`) with tachyon running but servicemanager dead, so
  attachment alone is not proof; the oracle is a VII element or a new firmware
  line, not the attach.
- **M5 the app service:** `vendor.google.edgetpu_app_service@1.0-service`
  needs `com.google.edgetpu_app_service-V6-ndk.so`; the CP3A images ship V3
  only. Find V6 in the owner's newer factory image or relink the V3 service.
- **M6 the GXP kernel path** if the binder chain still does not produce the
  setup: `gxp.ko` from the CP3A `vendor_dlkm`, built with
  `KCFLAGS=-DGXP_USE_DEFAULT_DOMAIN`, janeiro loaded first; watch for a VD
  reset (U219).

**Risk:** high (VD clients have reset the phone, U219); attended only, on the
charger.

### P5: first inference

With setup done (by any route), run a small compiled model through the stock
delegate in the chroot (`/vendor/model.tflite`), then `tools/tpu-acceptance` /
`tools/tpu-exec.py`. Record the model hash, tensor counts, the CPU reference
and `uname -r`. Only a real inference writes
`/var/lib/omamobile/tpu-setup-proven`. **Pass:** the output matches the
reference within tolerance and `omamobile-tpu --selftest` exits 0.

### P6: product and docs

`omamobile-tpu` keeps claiming no setup until the marker exists; add the
inference check to the package test against a fake door. Update
`TPU-STATUS.md`, `TPU-HISTORY.md`, this plan, `prompt.md`, the package version
and `docs/DEVICES.md`. `tools/pr-check`; no identifiers or vendor blobs.

## 4. Gated runbook

**R0 (read-only).** `omamobile-tpu --gate --json`; battery capacity; charger;
`systemctl is-active omamobile-modem`; `/dev/janeiro`; the chroot's `libdarwinn_hal.so`
sha256 (expect the CP3A `6c0bb7dd…` or the CP2A `7c0d3c8a…`). Stop if the gate
is not `ok` or `spent:true`.

**R1 (P2 build).** In `wt-tpu-stable`:
`KERNEL_DIR=$HOME/omamobile-kernel/wt-tpu-stable KERNEL_OUT=$HOME/omamobile-kernel/out-tpu-stable bin/omamobile kernel`;
then `bin/omamobile modules`, `DEVICE=cheetah … bin/omamobile images`. Stop on
any new `W=1` warning in the touched file.

**R2 (P2 flash).** `systemctl stop omamobile-modem`; `bin/omamobile push`
(writes and verifies slot B, then reboots). Verify `uname -r`, the gate and
`spent:false`; run one read-only client.

**R3 (P3/P4 device test).** Re-create the chroot's `/dev` and `/proc` views and
the binderfs mount; run `halcall device` in the background under `timeout`;
read `viiq` while alive, then dmesg with the firmware lines. One client per
boot. If the boot-success marker is missing (U412), treat every reboot as
spending one of slot B's three tries: keep them few and never test an
unproven image.

**R4 (P5 inference).** Delegate on a small model; expect the reference output;
record `uname -r`, the date, the model hash.

## 4a. Slot B's boot marker is refused on this bootloader (U412)

`omamobile-boot-success` fails every boot with `omamobile-bootctl: devinfo
version 3.19 is not the verified 3.15 layout; refusing to write`. The boot is
fine, but slot B is left unmarked, so each reboot spends one of ABL's three
tries before it falls back to slot A (stock recovery; on 2026-11-14 that
happened once, and `fastboot --set-active=b` + `fastboot reboot` recovered
Arch in about 20 s). `omamobile-bootctl dump /dev/sdd1` (read-only) shows slot
b `active: yes, successful: no, retry-count: 2` as of 2026-11-14 09:30 MST. Until the device package verifies the 3.19 layout, keep
reboots few, prefer `bin/omamobile push` (it does not clear the flag), and
never test an unproven image. Do **not** write devinfo by hand.

## 5. Decisions and do-not-repeat

- **The stable base is the base.** `wt-tpu-stable` is `kernel-2026.11.13` plus
  the TPU series; `out-tpu` is a development build and not a flash base.
- **One power-up, never `rmmod`/`insmod` `janeiro`** (U381, U382). Replace the
  module file and reboot.
- **The stock HAL's device view:** `/dev` bind-mounted, `/dev/edgetpu -> janeiro`.
- **`viiq` timing:** read it while the client is alive.
- **The build id in the queue is the firmware's reply, not the HAL's constant**
  (U408): slot 0's words are the KCI 11 reply bytes (`b7dc1f6a` -> `6a1fdcb7`).
  Do not "fix" a firmware version from it.
- **The CP2A HAL is not the A17 pair.** Its `SetupFirmware` sends the legacy
  code-0 message; the A17 pair's HAL blocks instead (U408). Use the matching
  pair for every test.
- **The "A14 firmware path is closed" claim (U55) is superseded:** the phone
  ran that exact image (sha `145993a4…`) for rev 60 and it loaded and powered
  up; the earlier reset is the reload/second-power-up class (U382). Keep the
  `.cp2a` backup; do not swap firmware without one.
- **Do not claim G0 passed.** U400 is a partial capture on a `user` build.
- **Keep the 50 % charge limit.** It is the owner's setting.
- **Document every negative.** A refuted hypothesis is progress; write it as a
  U-record with the command and the output.

## 6. References

- [TPU-STATUS.md](TPU-STATUS.md): U400-U413, the live status.
- [TPU-HISTORY.md](TPU-HISTORY.md): the full U-log and the archived rev 50.
- [TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md): the stock capture runbook.
- `prompt.md`: the handoff with commands, paths and current state.
- `tools/edgetpu-run.c`: the harness (`hal`, `halcall`, `setup`, `mapped`,
  `typesweep`, `elsweep`, `gate2`, …).
- `tools/tpu-setup.py`: build/decode the 128-byte setup command.
- `tools/tpu-fwxref.py`: adrp/add string xrefs in the firmware image.
- `~/omamobile-kernel/wt-tpu-stable`: the kernel worktree (uncommitted TPU
  bring-up + `viiq`); `out-tpu-stable`: its builds.
- `out/vendor-chroot-edgetpu`: the private CP2A chroot (`.cp2a` backups in the
  phone's `/var/lib/omamobile-tpu/chroot/vendor/lib64`).
- `~/omamobile-kernel/cp3a-image`: the CP3A factory extraction (private).
