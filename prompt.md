# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-14, rev 61.** Read this first in a new context, then `AGENTS.md`,
`device/cheetah/TPU-PLAN.md` (the plan of record) and
`device/cheetah/TPU-STATUS.md` (U400-U412, the live status). The full log and
the archived rev 50 are in `device/cheetah/TPU-HISTORY.md`. The stock capture
runbook is `device/cheetah/TPU-STOCK-ORACLE.md`.

**The goal is not met: no model has run on the TPU and no inference is
claimed.** Transport is alive on the matched CP3A pair, and rev 61 moved the
wall: neither the CP3A HAL nor the shipped driver sends the one-time setup, so
the A17 stack's producer is the Tachyon/GXP path.

## 1. Current state (verified 2026-11-14 ~09:15 MST)

- Phone on **slot B**, Arch Linux ARM, root over USB SSH. The modem is stopped
  before every reboot (it is `failed` afterwards by design; it may start again
  at the next boot, check `systemctl is-active omamobile-modem` before the
  next reboot).
- Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`
  (`kernel-2026.11.13`, `36d61a337`, + the TPU series at `7e980b090` + a
  read-only `viiq` debugfs), built in `wt-tpu-stable`, output
  `out-tpu-stable`, pushed to slot B.
- **Firmware: the CP3A image**, 1,039,168 B, sha256
  `7ea9100fc1bd0a6c42f6dd0a5593eeb017fd7b7d629795d9e84aac6c8984ec15`, at
  `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`. The CP2A image is
  kept as `…fw.cp2a` (985,344 B, sha256 `145993a4…`).
- **Chroot: the CP3A HAL pair**, `/var/lib/omamobile-tpu/chroot`:
  `libdarwinn_hal.so` 33,448,672 B (sha256 `6c0bb7dd…`), `libedgetpu_util.so`
  3,587,336 B, `libtachyon_core.so` 1,015,720 B. The CP2A originals are
  `*.cp2a` beside them (the HAL also has `.orig`, the pre-provider-patch copy,
  and `.provider`).
- `omamobile-tpu --json` -> `{"kernel":"…g7e980b090d87-dirty","device":true,`
  `"fw_info":"b7dc1f6a0000000003000000dd6f2d37","transport":"ok",`
  `"spent":false,"setup_proven":false}`; `--gate` -> `ok`.
- Battery at the owner's **50 % charge limit** (`omamobile-charge-limit.service`,
  `inhibit-charge`). Keep it.
- One TPU power-up per boot: **reboot before any second `/dev/edgetpu` client.**
  `omamobile-tpu --gate/--json` uses the KCI door and is safe.

### 1.1 What rev 61 established (U405-U410)

- **U405:** `entry[1]` hangs even with `/dev` present; no group, no KCI. It is
  not the setup producer. Do not retry it without a new instrument.
- **U406:** the stack rev 60 ran was the **CP2A pair**, not CP3A: the chroot's
  `SOURCE` is `CP2A.260705.006`; the firmware was sha `145993a4…`.
- **U407:** the CP3A firmware loads and powers up on the mainline driver
  (`power-up ok`, `loaded prod firmware (1.0 925724637)`, KCI 11 -> 0,
  `fw_info=b7dc1f6a…`, `spent:false`).
- **U408:** the matched CP3A HAL creates the group (`24/12 KiB`, `flags 0x38`),
  registers event 0, finalizes `detachable 1` with **no `mailbox_attached`**,
  and **blocks**. It submits no VII element; the firmware logs no gate line.
  Slot 0 of the queue holds the firmware-info reply bytes.
- **U409:** the CP3A factory's files: HAL 33.4 MB, firmware 1,039,168 B,
  `vendor_dlkm/janeiro.ko` 438,664 B, `vendor_dlkm/gxp.ko` 687,688 B.
- **U410:** the shipped `janeiro.ko` has no setup sender either
  (`mobile_firmware_setup_buffer` is the image load: GSA auth, `TPUF` magic,
  IOMMU mappings). So P2's "driver sends it" hypothesis is disfavoured and
  **P4 (Tachyon/GXP) is the lead**.

### 1.2 The Tachyon chain, rebuilt (U411)

- The p0a reinstall wiped the old chain root and `/root/tpu-*`; rebuild in
  `/var/lib/omamobile-tpu/chroot`.
- `mkdir -p /dev/binderfs` first, then `mount -t binder binder /dev/binderfs`
  (nodes `binder` 507:0, `hwbinder` 507:2, `vndbinder` 507:3); bind it into
  the chroot and mount `/proc` there.
- `com.google.edgetpu.tachyon-service` **runs and stays up** with no preload
  once `/proc` is mounted. The app service cannot link:
  `com.google.edgetpu_app_service-V6-ndk.so` is not in the CP3A images (V3
  only), so it needs the V6 library from another build or a V3-linked app
  service binary.
- `servicemanager` aborts on the stack protector: it is the stock `liblog.so`
  hidden-alias path (U32/U37). Install a `liblog.so` built from
  `tools/android-log-stderr.c`, but it must carry the stock versions
  (`LIBLOG`, `LIBLOG_L/M/O/Q/R`, `LIBLOG_37`, `LIBLOG_PRIVATE`, `LIBC`,
  `LIBC_N`; `libbase` needs `LIBLOG_M`/`LIBLOG_R`, `servicemanager` needs
  `LIBLOG`) or the linker refuses it. Use `.symver` aliases per version; a
  plain build fails with `cannot find "liblog.so" from verneed[0]`.
- With tachyon running and servicemanager still dead, the CP3A HAL attaches
  (`mailbox_attached 1`) but submits nothing. So the next gate is servicemanager
  → tachyon registration → the HAL's service call.
- **U413: servicemanager is up.** Two fixes: (a) the stock `liblog.so`'s
  `bl __stack_chk_fail` at file offset `0x60d0` NOPed (untouched copy kept as
  `liblog.so.orig`; patched sha256 `d4703168…`); (b) `libselinuxallow.so` built
  with `tools/android-selinux-allow.map` (symbols `@@LIBSELINUX_R`), preloaded
  with `libabortmsg.so`:
  `LD_PRELOAD=/system/lib64/libabortmsg.so:/system/lib64/libselinuxallow.so setsid chroot $R /system/bin/servicemanager /dev/vndbinder`.
  A shell wrapper fails (the chroot has no `/system/bin/sh`); the host
  `chroot`'s own "cannot be preloaded" warnings are noise.
- Tachyon now aborts *because* servicemanager is up: `ABORT-MSG Check failed:
  status == STATUS_OK` (its `addService` returned non-OK). Installing
  `device/cheetah/tpu-vintf-manifest.xml` at `$R/vendor/etc/vintf/manifest.xml`
  did not clear it, and servicemanager logs no `Found`/`register` line. Next:
  make the lazysvc shim print the real `AStatus` from
  `AServiceManager_addService`, and run servicemanager with `-v`.

### 1.3 The wall in one paragraph

Every AP-side VII element is refused before parsing (`Setup is not done yet
received a command of type 0`, `0xf000009`). Element code, class byte, scalar
fields, flatbuffer shape and the payload are all refuted as selectors; KCI has
no setup code and 15/16 assert on host calls; the CP2A HAL sends the obsolete
legacy message; the CP3A HAL sends nothing and waits. The A17 setup is produced
by the **Tachyon core on the GXP**, over the TPU mailbox the kernel maps
(`GXP_MAP_TPU_MBX_QUEUE`). That is the only route left, and it is P4.

## 2. Next steps, in order

### 2.0 The boot marker is refused (U412, read before any reboot)

`omamobile-boot-success` fails every boot: `omamobile-bootctl: devinfo version
3.19 is not the verified 3.15 layout; refusing to write`. Slot B is unmarked,
so each reboot spends one of ABL's three tries; when they run out the phone
falls back to slot A's stock recovery (seen 2026-11-14; recovered with
`fastboot --set-active=b` + `fastboot reboot`). Keep reboots few, prefer
`bin/omamobile push` (no `--set-active`), and never test an unproven image
until the device package learns the 3.19 layout. Never write devinfo by hand.
As of 2026-11-14 09:30 MST `omamobile-bootctl dump /dev/sdd1` reads slot b
`active: yes, successful: no, retry-count: 2`.

### 2.1 Rebuild the Tachyon chain (the p0a reinstall wiped it)

The chain used to live in `/usr/lib/omamobile-vendor/edgetpu/root` with
`/root/tpu-exec.py`, `/root/tpu-hold` and `/root/tpu-chain-exec.sh`; none of
them is on the phone now. Rebuild it **into the TPU chroot** (it already has
the CP3A service binaries):

- service binaries: `system/bin/servicemanager`,
  `vendor/bin/hw/com.google.edgetpu.tachyon-service`,
  `system_ext/bin/hw/vendor.google.edgetpu_app_service@1.0-service`,
  `vendor/bin/hw/vendor.google.edgetpu_vendor_service@1.0-service`,
  `vendor/bin/hw/android.hardware.power-service*`,
  `vendor/bin/hw/android.hardware.neuralnetworks@service-darwinn-aidl`,
  `vendor/bin/hw/android.hardware.edgetpu.logging@service-edgetpu-logging`;
- shims: `system/lib64/libpropsshim.so` is present; the rest are built from
  `tools/android-*.c` with the pinned clang
  (`~/.cache/omamobile/toolchain/clang-r596125/bin/clang`,
  `--target=aarch64-linux-android30 -shared -fPIC -nostdlib`);
- `tools/tpu-exec.py` (runs a bionic binary with `LD_PRELOAD` without poisoning
  the host shell) and `tools/tpu-hold.c` (holds the boot's power-up).

Start order (from `tools/tpu-chain-exec.sh`, adapted to
`R=/var/lib/omamobile-tpu/chroot`): `mkdir -p /dev/binderfs` then
`mount -t binder binder /dev/binderfs` (the mkdir is required; without it the
mount fails and `servicemanager` reports the missing `/dev/binder`), bind it
into the chroot, symlink `binder`, `hwbinder`, `vndbinder`, bind `/dev`,
`edgetpu -> janeiro`, `mount -t proc proc $R/proc`, start servicemanager on
`/dev/vndbinder`, then power HAL, vendor service, `tpu-hold`, tachyon service,
app service. Check with `pgrep` and each service's `/tmp/*.log`.

**Pass:** tachyon registers (`IComputeService/default`), the app service stays
up, and `tpu-hold` holds the power-up. **Stop:** a service that segfaults on a
missing library or prop (name it; do not add a shim blindly). **Risk:** low
until a TPU client runs.

**State at rev 61 (U413):** servicemanager stays up with the patched liblog and
the versioned SELinux shim; tachyon aborts at `addService` (`status ==
STATUS_OK`) even with the VINTF manifest installed. The app service still has
no V6 NDK library. The chain is not ready for 2.2 yet.

### 2.2 Run the CP3A HAL against the chain (one boot, one power-up)

On a fresh boot, chain up first, then in the background:

```sh
timeout 60 chroot $R /vendor/bin/edgetpu-run-new halcall device 45
```

Read `viiq` while it is alive, dmesg (`janeiro|edgetpu|vii|setup`), the
service logs and the gate. **Pass:** the HAL gets past the detachable finalize
(a `mailbox_attached` line, a VII element, or a new firmware line).
**Stop:** a reset, a second power-up, or an oops. **Rollback:** reboot.
**Do not spend this boot until tachyon registers:** slot B reads
`successful: no, retry-count: 2` (U412), and every unmarked boot spends one.

### 2.3 The GXP side, if the chain alone does not lift the block

`gxp.ko` is at `~/omamobile-kernel/cp3a-image/vendor_dlkm/gxp.ko`. The earlier
work (U216/U217/U225) built it with `KCFLAGS=-DGXP_USE_DEFAULT_DOMAIN` and got
`Core 0 is alive!` / `TOP access from core 0 successful!` on the default IOMMU
domain, with `janeiro` loaded first (gxp imports `edgetpu_ext_driver_cmd`).
The vendor GXP firmware (`gxp_callisto_fw_core*`) is in the vendor image. A VD
client can reset the phone (U219): attended only, on the charger, log streamed.

### 2.4 The first inference (after any route clears the gate)

Delegate on a small TPU-compiled model in the chroot, then
`tools/tpu-acceptance` / `tools/tpu-exec.py`. Record the model hash, tensor
counts and the CPU reference. Only a real inference writes
`/var/lib/omamobile/tpu-setup-proven`; `omamobile-tpu --selftest` then exits 0.

## 3. Commands

```sh
# Phone state (read-only)
tools/phone-ssh --fresh 'uname -r; omamobile-tpu --json; omamobile-tpu --gate'
tools/phone-ssh --fresh 'cat /sys/class/power_supply/max170xx_battery/capacity'
tools/phone-ssh --fresh 'systemctl is-active omamobile-modem'

# Chroot device view (after every reboot)
R=/var/lib/omamobile-tpu/chroot
mountpoint -q "$R/dev" || mount --bind /dev "$R/dev"
ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc

# One device client, captured
setsid sh -c "timeout 45 chroot $R /vendor/bin/edgetpu-run-new halcall device 30 \
  > /var/tmp/dev.log 2>&1; echo RC=\$? >> /var/tmp/dev.log" &
sleep 12; cat /sys/kernel/debug/edgetpu/janeiro/viiq; cat /var/tmp/dev.log
dmesg | grep -iE 'janeiro|edgetpu|vii|setup' | tail -40
omamobile-tpu --json

# Clean reboot (always stop the modem first)
systemctl stop omamobile-modem; systemctl reboot

# Firmware rollback to the CP2A pair (if needed)
cp /usr/lib/firmware/updates/google/edgetpu-janeiro.fw.cp2a \
   /usr/lib/firmware/updates/google/edgetpu-janeiro.fw
R=/var/lib/omamobile-tpu/chroot
for f in libdarwinn_hal.so libedgetpu_util.so libtachyon_core.so; do
  cp -a "$R/vendor/lib64/$f.cp2a" "$R/vendor/lib64/$f"; done

# Kernel (stable base + TPU series + viiq)
KERNEL_DIR=$HOME/omamobile-kernel/wt-tpu-stable \
KERNEL_OUT=$HOME/omamobile-kernel/out-tpu-stable bin/omamobile kernel
KERNEL_DIR=$HOME/omamobile-kernel/wt-tpu-stable \
KERNEL_OUT=$HOME/omamobile-kernel/out-tpu-stable bin/omamobile modules
DEVICE=cheetah KERNEL_OUT=$HOME/omamobile-kernel/out-tpu-stable bin/omamobile images
KERNEL_OUT=$HOME/omamobile-kernel/out-tpu-stable bin/omamobile push

# Harness rebuild (laptop, pinned clang + bionic from the chroot)
CL=$HOME/.cache/omamobile/toolchain/clang-r596125/bin/clang
C=out/vendor-chroot-edgetpu/root
"$CL" --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
  -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
  -o out/tpu-client/edgetpu-run-new tools/edgetpu-run.c \
  -L"$C/apex/com.android.runtime/lib64/bionic" -L"$C/system/lib64" -L"$C/vendor/lib64" \
  -llog -lc -lm -ldl -ledgetpu_util -ldarwinn_hal
tools/phone-ssh --fresh 'cat > /var/lib/omamobile-tpu/chroot/vendor/bin/edgetpu-run-new && chmod 755 /var/lib/omamobile-tpu/chroot/vendor/bin/edgetpu-run-new' \
  < out/tpu-client/edgetpu-run-new
```

## 4. Safety and privacy

- Only `boot_b`, `init_boot_b`, `vendor_boot_b`, `vendor_kernel_boot_b`,
  `dtbo_b` and `userdata` are ours, through the named tools. Never touch
  bootloader, radio, `devinfo`, `persist`, `efs*`, `modem*`, `vbmeta`; never
  slot A or `--set-active` without the owner.
- Never weaken the storage guard; never mount Android partitions read-write.
- Never `rmmod`/`insmod` `janeiro`; replace the module and reboot (U382).
- One power-up per boot; after a device client, reboot.
- Stop the modem before a reboot/`push`; `systemctl reboot` is the clean way.
- The NV backups, the stock capture, the factory image, the vendor chroot and
  the extracted HALs are private: never commit, paste or copy them. No serial,
  IMEI, MAC or SSID in public copy.
- The 50 % charge limit stays. Announce display/brightness/haptics/shell
  restarts and reboots before running them.

## 5. Files

- `device/cheetah/TPU-PLAN.md`: rev 61, the plan of record (P0-P6).
- `device/cheetah/TPU-STATUS.md`: U400-U413, the live status.
- `device/cheetah/TPU-HISTORY.md`: the full log; U411-U413 at the top.
- `device/cheetah/TPU-STOCK-ORACLE.md`: the stock capture runbook (G0 partial).
- `tools/edgetpu-run.c`: harness (`hal`, `halcall init|device|call`, `raw`,
  `setup`, `mapped`, `gate2`, `typesweep`, `elsweep`, `e12sweep`, `cmdsweep`).
- `tools/tpu-setup.py`: build/decode the 128-byte setup command.
- `tools/tpu-fwxref.py`: adrp/add xrefs in the firmware image.
- `tools/tpu-hold.c`, `tools/tpu-exec.py`, `tools/tpu-chain-exec.sh`: the
  chain (needs rebuilding on the phone).
- `~/omamobile-kernel/wt-tpu-stable`, `out-tpu-stable`: kernel and builds.
- `~/omamobile-kernel/cp3a-image`: the CP3A factory extraction (private).
- `/var/lib/omamobile-tpu/chroot`: the CP3A vendor chroot (private).
- `~/omamobile-backups/tpu-stock-20261114`: the private partial G0 capture.

## 6. Do not repeat

- Do not read `cannot open hal` as a HAL failure; check the harness binary and
  its modes first (U403).
- Do not run `halcall` without `/dev` mounted and `/dev/edgetpu` present.
- Do not read `viiq` after the client exits.
- Do not "fix" a firmware version from the queue's first word: it is the
  firmware-info reply (U408).
- Do not use the CP2A HAL as the A17 pair; it sends the legacy code-0 message.
- Do not retry `entry[1]` (U405), the element-code sweep (U273), the KCI 15/16
  payload sweeps (U376-U380) or the KCI 6 route (U349): each is answered.
- Do not use `tests/packages` as a TPU signal: its two Bun-host failures are
  environmental (U401).
- Do not claim G0 passed; U400 is a partial capture on a `user` build.
