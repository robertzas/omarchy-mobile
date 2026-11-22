<!-- SPDX-License-Identifier: MIT -->
# kebab chainload

Stage 1 of the OnePlus 8T (kebab, SM8250) qcom-abl boot path. ABL refuses
header v2 under `fastboot boot`, and a header v4 `boot.img` ramdisk is ignored
(stock DTB comes from the flashed dtbo/vendor path). The chain:

1. Pack our kernel with a built-in initramfs (`/omamobile/…`) and
   `CONFIG_CMDLINE_FORCE rdinit=/omamobile/init` as a kernel-only header v4
   image (`tools/dodge-chain pack`, also via `bin/omamobile images` when
   `BOOT_METHOD=qcom-abl`).
2. Stage 1 (`init` here) runs as PID 1. It mounts proc (and optionally sysfs)
   only, never opens a block device, compares this boot's memory `reg` with the
   copy saved at pack time from `$LIVE_DTB`, appends `androidboot.slot_suffix`
   from `/proc/bootconfig`, then `/proc/device-tree/chosen/bootargs`, then the
   packed `/omamobile/slot_suffix` (from `OMAMOBILE_SLOT`) when absent, and
   `kexec -c` into stage 2.
3. Stage 2 is the kebab kernel `Image`, the kebab DTB (live memory map from
   `$LIVE_DTB`), and the shared initramfs from `bin/omamobile initramfs`
   (`INITRAMFS_INIT=/initramfs/init`).

`bin/omamobile images` refuses `qcom-abl` unless this directory exists and
passes `CHAINLOAD_DIR` into `tools/dodge-chain`, so the next Qualcomm phone
cannot inherit another phone's splash address, panel geometry or memory map.

## Files

- `init` — stage 1 PID 1. No storage writes.
- `stage2-dtb.py` — builds stage 2's DTB from the board DTB plus the rooted
  live FDT's memory map. `$LIVE_DTB` is never committed. Kebab framebuffer
  values live only in this script.
- `resolve-slot-suffix.sh` — slot-suffix resolution helper (same logic as
  `init`, for tests).

## Variables

See `tools/dodge-chain`. Defaults that match the intended boot:

- `DTB_OPTS='splash fb'` (use the ABL splash framebuffer/simplefb on kebab)
- `STAGE2_CMDLINE` — from the descriptor's `CMDLINE` (via `bin/omamobile`) or
  `rdinit=/init clk_ignore_unused pd_ignore_unused panic=10 console=tty0`
- `LIVE_DTB` — required; path to the rooted live FDT (outside the tree)
- `CHAINLOAD_DIR` — required; this directory
- `KERNEL_DIR` — required; same tree stage 2 was built from

Nothing here is installed by `packages/omamobile-device-kebab`. Stage 2 carries
the shared storage guard; stage 1 never reaches it.

`stage2-dtb.py` refuses either DT unless its root compatible contains
`oneplus,kebab` and its model is exactly `OnePlus 8T`. Run the offline fixtures
with a `dtc` on `PATH`: `python3 -I tests/kebab-chainload.py`. They cover live
memory replacement, extra-memory removal, simple-framebuffer preservation and
creation, slot precedence/fallbacks, and wrong-identity/missing-reservation
refusal. Six fixtures passed on 2026-11-22; no phone is used.

Working reference for kebab (SM8250) drivers/DT/boot flow: postmarketOS
`linux-postmarketos-qcom-sm8250` and OnePlus 8T device support
(`device/oneplus/kebab` family), plus mainline `sm8250-oneplus-kebab.dts`.
