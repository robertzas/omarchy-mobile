<!-- SPDX-License-Identifier: MIT -->
# OnePlus 8T (kebab): first light and guarded install

Status (2026-11-24): **O1/O2/O4 and O3's isolated kernel, base-module,
release-initramfs, synthetic-chain and device-package builds pass; a verified
offline rootfs now also passes its full smoke test; no Omarchy kernel or
package has run on kebab**. The combined first-light/NPU work is in
`~/omamobile-kernel/wt-kebab-npu` on `omamobile-kebab-npu`, based on
`origin/omamobile` at `26867fc4e826a03d1095341af50b6165d4ea5164`, with output
`~/omamobile-kernel/out-kebab-npu`. The final boot image still requires an
approved stock `LIVE_DTB`; no final boot image, flash, wipe or partition write
has been made. A fastboot candidate reported `kona` and unlocked but no model;
it was rebooted with approval for identification and did not re-enumerate. The
owner has confirmed `kona` as a valid OnePlus 8T identifier, so fastboot
identity is accepted. An official OxygenOS 11.0.12.12 OTA and reduced stock
recovery image are preserved, but every fastboot write failed before
completion and critical unlocking did not respond. Factory Android is not
restored, `LIVE_DTB` is still absent, and the owner will re-unlock only after
a verified stock restoration. The rootfs is
`out/kebab/omamobile-rootfs-kebab-2026.11.24-aarch64.img.zst`, SHA-256
`85c62586149ffb5d60d201784ec573b1092e412cd0508a458544e1070c683bad`.
The NPU has a separate plan in [NPU-PLAN.md](NPU-PLAN.md), and no NPU
functionality is claimed.

Read [CONTRIBUTING.md](../../CONTRIBUTING.md) §3 before any device step. The
human approves every reboot, RAM boot, flash, slot change, driver load, and
other hardware-affecting step. A command in this document is a runbook entry,
not permission to run it.

## 1. Goal and non-goals

The first goal is a RAM-booted mainline kernel with a console, USB networking,
fresh SSH access, and every UFS disk and partition read-only except an explicit,
verified allowlist. Only after that gate passes do we install Arch on
`userdata`, keeping a verified stock recovery path.

This plan does not authorize:

- unlocking or relocking a bootloader;
- changing the active slot or slot-successful bits;
- flashing any partition, including `boot_b` or `userdata`;
- writing `vbmeta`, firmware, modem, calibration, identity, or GPT data;
- treating a working reference Linux port as evidence that this port boots; or
- loading NPU firmware or userspace before the NPU plan's own gates pass.

## 2. Identity is a per-operation prerequisite

`172.16.42.1`, a USB interface name, an mDNS name, and fastboot's `kona`
product are **not unique OnePlus 8T identities**. `kona` names the SoC family.
Never substitute one of them for device verification.

Before every device-affecting invocation, establish all applicable evidence
again, on that same connection:

1. Pin the USB device by serial in the command. Never paste the serial into the
   repository, a public log, or a plan result.
2. In stock Android, require `ro.product.device=kebab` and an independent
   kebab model/vendor-device property. Record the values privately.
3. In fastboot, require the same pinned serial and the descriptor's expected
   product (`kona`, currently inferred). Also require the unlocked state and
   record the current slot and slot flags. If only `kona` is known and there is
   no fresh proof that this same physical device is kebab, stop.
4. In Linux, require `/proc/device-tree/compatible` to begin with
   `oneplus,kebab` and the model to be `OnePlus 8T`. Every script that loads a
   module, starts firmware, changes a sysfs setting, installs files, or writes
   storage must perform this check at its start on the connection it will use.
   Do not cache a successful check for a later SSH session.

A mismatch, missing value, ambiguous device list, unexpected reconnect, or
changed host key is a stop condition. Do not "fix" the descriptor to match a
different phone.

## 3. Sources and checked facts

Path abbreviations:

- `D/` = this repository's `device/kebab/`;
- `K/` = the reference copies under `kernel/arch/arm64/boot/dts/qcom/` in this
  repository, **not** an integrated Omarchy kernel;
- `P/` = the owner's private reference checkout and captures, kept outside this
  repository.

Facts marked [V] were checked in source or by host-only tests. [I] is an
inference that requires a device capture.

- [V] `D/device.conf` names `kebab`, `sm8250`, `oneplus,kebab`,
  `qcom/sm8250-oneplus-kebab.dtb`, `BOOT_METHOD=qcom-abl`, `BOOT_IMAGES=boot`,
  and `UFS_RW="boot_b userdata"`. Only `boot_b` and `userdata` may eventually
  be writable; no other partition is permitted.
- [V] `K/sm8250-oneplus-kebab.dts:8-11` describes a OnePlus 8T with
  `oneplus,kebab`, `qcom,sm8250`, and `qcom,kona` compatibles.
- [V] `K/sm8250-oneplus-common.dtsi:184-269` carries kebab's reserved-memory
  layout, including `npu_mem`, CDSP memory, the framebuffer, and ramoops. The
  addresses must still be checked against the phone's live DT and `/proc/iomem`.
- [V] The reference board DTS enables ADSP, CDSP, SLPI, display, GPU, video,
  USB, UFS, and other blocks. Those nodes are not all first-light-safe. The
  kernel integration must disable every unproven remote processor and
  peripheral and enable them one at a time, not import the reference `okay`
  settings wholesale.
- [V] `bin/omamobile images` accepts `qcom-abl`, requires `LIVE_DTB`, builds the
  two-stage chain through `tools/dodge-chain`, and copies the result to
  `$KERNEL_OUT/images/boot.img` (`bin/omamobile:809-856`).
- [V] `bin/omamobile flash`, `push`, and `fastboot` refuse `qcom-abl` before
  phone I/O. `tests/boot-method` passed on 2026-11-20, including those refusal
  paths and the chain-image nesting checks.
- [V] Stage 1 disables UFS, mounts no block device, compares the live memory
  map with the packed copy, and only then kexecs stage 2
  (`D/chainload/init:85-116`). Stage 2 carries the shared storage guard.
- [I] The kebab ABL behaviour described in `D/chainload/README.md` (header-v2
  rejection and an ignored header-v4 ramdisk) comes from the reference work,
  not from an Omarchy boot on this phone. Do not turn it into a flashing
  recipe before capturing the exact stock ABL and boot-image metadata.
- [I] `FASTBOOT_PRODUCT=kona` is expected but unverified on the owner's phone.
- [I] The UFS LUNs, logical block size, partition numbers, slot-retry
  behaviour, stock AVB state, anti-rollback floor, and button recovery timing
  are unknown here. Do not copy dodge's `sde`, GPT offsets, retry counts, or
  firmware-copy procedure to kebab.

## 4. Corrections to the earlier scaffold

1. The old status said "works" without an Omarchy hardware run. The status is
   now WIP/offline, and reference results are labelled as such.
2. The old flash example used unsuffixed and non-existent Pixel-style images.
   Kebab has only `boot` in its descriptor. Raw fastboot write commands are
   removed; all persistent writes remain blocked until the guarded tooling
   supports this device.
3. `scripts/npu-enable-pmos.sh` is not an implementation and must never be a
   substitute for first light, an installer, or NPU validation. The executable
   stub refuses every invocation; see the NPU plan.
4. `clk_ignore_unused` and `pd_ignore_unused` in the descriptor are first-light
   diagnostics, not production power management. Remove them after all needed
   clock, regulator, interconnect, and power-domain consumers are described and
   runtime-idle measurements are clean.
5. The NPU is not an M1 boot step. It starts only after the guarded Linux base,
   matching modules, firmware provenance, SMMU checks, logging, and recovery
   arrangements in [NPU-PLAN.md](NPU-PLAN.md).

## 5. Offline work, completable without a phone

### O0. Preserve provenance and recovery inputs

- Record the exact reference repository commit used for every imported DTS or
  driver, its licence, and any local changes.
- Keep stock captures, factory images, QAIRT downloads, firmware, model files,
  serials, and partition backups outside git or under the ignored `out/` tree.
- Obtain the owner's matching OnePlus stock image and published checksum. Do
  not download or flash an older build across an anti-rollback boundary.

### O1. Integrate a minimal kernel board

Base the combined `omamobile-kebab-npu` topic on the maintainer's current `omamobile` kernel. Add the
SM8250 SoC/board changes as upstream-style commits: bindings, driver fixes,
then DTS. The reference files under `K/` are inputs, not drop-in patches.

The first-light DT must contain only what is required for the console, USB,
UFS behind the guard, watchdog, and ramoops. Keep ADSP, CDSP, SLPI, NPU, modem,
video, camera, audio, and other unproven blocks disabled. Compare every
reserved-memory region against the live stock DT and `/proc/iomem` before
allowing a remote processor to use it.

### O2. Make the kernel configuration explicit

Add a kebab-specific fragment for the options the board actually uses. Built-in
support is required for the storage guard, UFS, USB gadget, serial/console, and
any watchdog needed before initramfs modules load. Include Qualcomm SMMU,
RPMh, interconnect, remoteproc/PAS, pstore/ramoops, and QRTR support as needed,
but do not enable unbound hardware merely because its config exists.

Record the final `.config`, kernel release, compiler, and DTB hashes. NPU
modules must be built later from the exact same source, config, and toolchain
as the running kernel; `vermagic` alone is not provenance.

### O3. Build in isolated directories

After O1/O2 and a rooted stock `LIVE_DTB` are available, the host-only build is:

```sh
export DEVICE=kebab
export KERNEL_DIR="$HOME/omamobile-kernel/wt-kebab-npu"
export KERNEL_OUT="$HOME/omamobile-kernel/out-kebab-npu"
bin/omamobile kernel
bin/omamobile modules
bin/omamobile initramfs
LIVE_DTB=/private/path/to/kebab-live.dtb bin/omamobile images
```

Expected output is `$KERNEL_OUT/images/boot.img`, not a Pixel
`init_boot`/`vendor_boot` set. The image builder must not contact a phone.
Record its SHA-256 and inspect its header, embedded DTB, stage-2 command line,
slot suffix, initramfs, and storage allowlist before any boot.

### O4. Run host checks

Required before the first device gate:

```sh
tests/boot-method
packages/omamobile-device-kebab/test/all
python3 -I -c 'import ast, pathlib; ast.parse(pathlib.Path("device/kebab/chainload/stage2-dtb.py").read_text())'
sh -n device/kebab/chainload/init
sh -n device/kebab/chainload/resolve-slot-suffix.sh
```

On the kernel branch, run `checkpatch --strict`, `W=1`, `dt_binding_check`,
`CHECK_DTBS=y`, and `tools/kernel-pr-check --build` as applicable. Add fixtures
for kebab's live-memory replacement, framebuffer reservation, slot-suffix
fallback, and refusal on a mismatched DT. No test may require a phone.

### O1-O4 result on 2026-11-22

- O1: `sm8250-oneplus-kebab.dts` is a new minimal board, not the reference
  board wholesale. Only UART, USB2 peripheral, UFS behind the guard, and the
  bootloader framebuffer are enabled; all remote processors and unrelated
  blocks are disabled. Static NPU/PAS resources are present but disabled.
- O2: `device/kebab/kernel.config` merges after the shared fragment. UFS, USB
  gadget, serial, watchdog, pstore, SMMU, RPMh, and the framebuffer clock path
  are built in; PAS and MDT loader remain modules and FastRPC is disabled.
- O3: the full kernel and modules built with pinned clang 22.0.2. Release:
  `7.3.0-rc6-omamobile-push1-g8d50231ca275`; `Image.gz` SHA-256:
  `70a68cbbd77b6065edd9b01fc7642f55077f4f650db92b1529beb37a0068868b`.
  Static-NPU base DTB SHA-256:
  `df39d4254b378857005cb93746d91be15910c1eb89078153139927fae3036062`.
  Final `.config` SHA-256:
  `d56e4684c6dc4c3e7c61dfa99136d5b22544cb31b976d871072e9491a05f1bfb`.
  **The final boot image is not built:** H1's approved stock `LIVE_DTB` is
  unavailable, so modules/initramfs/images and O3's image inspection remain
  open. No output is represented as boot-tested.
- O4: `tests/kebab-chainload.py` passes six real-DTC fixtures;
  `tests/kebab-kernel.py` passes seven build/static-DT fixtures with
  `KEBAB_NPU_REQUIRE_NODE=1` and `KEBAB_NPU_ATTENDED_DTB=1`.
  `CHECK_DTBS=y W=1` passes with only two existing
  SM8250 DSI warnings. The full kernel PR build also passes all 10 touched C
  files and all 349 device trees with no new warnings. Direct strict checkpatch
  reports zero errors; the required human Signed-off-by remains outstanding.

### O5. Close the persistent-install design before writing a writer

A safe kebab installer/update path needs all of the following, each tested
against fake fastboot/UFS fixtures first:

- serial pinning, independent kebab identity, codename confirmation, an
  allowlist, and a dry run;
- the actual UFS LUN layout and partition names, with no `sda` assumption;
- stock boot/DTBO metadata and AVB behaviour for this exact ABL;
- matching stock recovery images and a demonstrated buttons-only fastboot path;
- a decision on Qualcomm slot flags, with kebab's own CONTRIBUTING §3.1 entry
  if a GPT write is proposed; and
- read-back verification and a rollback set built by the same toolchain.

Until those exist, do not bypass the tools with a hand-written flash command.

### O6. Prepare the NPU offline

Complete NPU gates N0-N3 in [NPU-PLAN.md](NPU-PLAN.md): source/licence audit,
matching kernel/module build, static DT design, firmware/userspace manifests,
model correctness fixtures, and tests. Do not copy the reference rootfs or use
its pmOS flash path as the Omarchy installation method.

## 6. Attended hardware runbook (not currently authorized)

Every row requires the human's explicit go-ahead immediately before it runs.
Read-only steps come first. A fresh identity check from §2 is part of every
row, including rows labelled read-only when a device is accessed.

| Gate | Action | Expect / pass | Stop condition | Rollback / recovery | Risk |
| --- | --- | --- | --- | --- | --- |
| H0 | Inspect stock Android over one pinned ADB connection; capture only the required model, device, build, slot, and unlock properties privately | Two independent properties identify kebab; exact stock build and active slot recorded | Wrong/ambiguous device, locked bootloader, or missing recovery image | None; no state change | Low |
| H1 | Capture stock facts and rooted live FDT, dmesg, iomem, interrupts, modules, partition names, and firmware list into private storage | Capture is complete, kebab-compatible, and contains no unexpected second device | Any read requires an unsafe register access; capture is incomplete | None; do not run raw register probes | Low |
| H2 | Enter fastboot with the human, then read product, unlock state, current slot, slot flags, partition sizes, and bootloader variables using the pinned serial | Same physical kebab; stock slot and all recovery facts recorded | `kona` is not corroborated by the owner's explicit target confirmation and pinned serial, values differ from stock, or any requested write appears | Stay in fastboot or boot verified stock with the human | Low |
| H3 | After O0-O4 and a separate approval, RAM-boot exactly the hashed `$KERNEL_OUT/images/boot.img` with `fastboot -s <serial> boot ...` | Mainline console appears; USB NCM/ACM and fresh SSH come up; no partition was flashed | No USB, wrong DT, memory-map mismatch, watchdog/reset loop, storage error, or unexpected slot change | Human uses kebab's verified button path to fastboot and boots verified stock; do not repeatedly spend slot retries | Medium |
| H4 | On a fresh SSH connection, recheck compatible/model, kernel release, UDC state, mount table, and every UFS disk/partition `ro` flag | `oneplus,kebab`; no unexpected writable node; no Android filesystem mounted; no kernel/SMMU/UFS errors | Any unexpected writable partition, guard failure, oops, or identity mismatch | Stop all driver work; return to stock through the attended recovery path | Low |
| H5 | Take a complete private, read-only recovery/NV backup and verify each copy against a second read and SHA-256 | All required partitions copied and checked; stock boot images restorable | Missing partition, changing hash, I/O error, or non-read-only source | No further bring-up; preserve the partial copy only as diagnostics, never as a valid backup | Low |
| H6 | Only after O5, run the implemented guarded installer's dry run and inspect every proposed write | Exactly kebab's allowed slot-B boot image and `userdata`; nothing else | Any extra partition, wrong slot/LUN, missing backup, unverified stock recovery, or missing human approval | No write; fix tooling and repeat dry run | Low |
| H7 | Persistent install, separately approved after H6 | Guarded writer completes and reads back every byte; fresh boot reaches Arch behind the guard | Any failed write/readback or boot anomaly | Use the preverified recovery images and human-approved restore runbook | **High** |

H3 is a RAM boot, not a persistent installation and not a safe no-op: it still
changes the running hardware and may consume a slot retry. H7 has no executable
command today. The current raw-fastboot scaffold must not be used as a
replacement for H6/H7.

## 7. Subsystem order after first light

1. Verify watchdog, pstore, UFS guard, USB reconnect, and a known-good recovery
   boot before enabling other drivers.
2. Bring up clocks, regulators, pinctrl, SMMU, and interconnect with consumers
   explicitly described; establish an idle-power baseline.
3. Bring up touch/buttons, display/GPU, battery/charging, Wi-Fi/Bluetooth, and
   thermal management in separate gated plans.
4. Start the NPU track from [NPU-PLAN.md](NPU-PLAN.md) once its base dependencies
   are present. It does not require the modem, audio, camera, or a production
   desktop, and CDSP/FastRPC evidence must not be conflated with HTA execution.
5. Continue with sensors/audio, suspend/power, modem/GNSS/NFC, cameras,
   fingerprint, and update/release integration, each with its own plan and
   backup requirements.

## 8. Results and open questions

### Host results, 2026-11-20

- `tests/boot-method`: pass.
- `packages/omamobile-device-kebab/test/all`: pass.
- Chainload Python and shell syntax checks: pass.
- No kernel build was attempted by this plan revision; no hardware was
  contacted.

### Open questions

- What exact stock build, ABL version, AVB state, anti-rollback floor, and boot
  image layout does the owner's kebab have?
- Does fastboot report `kona`, `kebab`, or another value, and what second
  identity proof is available in that mode?
- What are the UFS LUNs, logical sector size, partition names, and slot flag
  semantics? Is any GPT operation actually needed, and can it be avoided?
- Does the two-stage RAM image boot without spending excessive slot retries,
  and does USB remain stable under backup-sized reads?
- Which watchdog and recovery latch are safe on kebab? Deliberate watchdog and
  panic tests require their own later approval and runbook.
- Which stock firmware files match the NPU driver and QAIRT version? See the
  NPU plan; do not answer this from another OnePlus model.
