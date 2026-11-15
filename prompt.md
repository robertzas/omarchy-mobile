# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-14, rev 68.** Read this first in a new context, then `AGENTS.md`,
`device/cheetah/TPU-PLAN.md` (the plan of record) and
`device/cheetah/TPU-STATUS.md` (U439 at the top). The full log is in
`device/cheetah/TPU-HISTORY.md`; the stock capture runbook is
`device/cheetah/TPU-STOCK-ORACLE.md`.

**The goal is not met: no model has run on the TPU and no inference is
claimed.** The transport is alive, the in-process DBA route opens the device
(U435), and the runtime's own TPU fd is mapped into the GXP firmware with
core 0 running for seconds before its first command (U437-U439). The firmware
still answers "Setup is not done yet ... type 0": neither the GXP core start
(U223/U225), nor the map (U437), nor the map with time (U439) produces the
one-time setup. A core pre-start cannot run earlier, because the VD allocation
needs the TPU powered (U438). The remaining routes are the runtime's setup
sender (`0x1610cc`, gated on `this+0x198`) and the stock slot-A oracle.

**Rev 64 (U427/U428).** U427: the DBA factory had been blocked because the
harness ran it from an `LD_PRELOAD` constructor; bionic's linker holds
`g_dl_mutex` during `soinfo::call_constructors`, so the factory's workers
waited on `__dl_g_dl_mutex` while the constructor thread waited on the factory.
Running the flow on a spawned thread (`MODE=cthread`) and holding the process
with `TPU_WAIT=1` returns the factory (`entry -1 rc=0`, a HAL object). U428:
the C API table's device-create shim `t[4]` then reaches `finalize`,
`OPEN_DEVICE ret 0` and `mailbox_attached 1`, and blocks while the runtime
holds the firmware wakelock; `viiq` shows a live group, but the gate stays
closed. The runtime's own strings (`Hal::CreatePredictor`,
`firmware_setup_done_`, `Firmware setup failed…`) place the setup producer
there.

**Rev 66 (U434-U435).** U434: the h12 create was blocked in
`DarwinnMetricsLogger_Create` → `BackendUnifiedServiceManager::toBinderService`
→ `WaitForPropertyCreation`; the chroot has no binder property service. The
`libnometrics.so` shim (unversioned `AServiceManager_isDeclared` → false),
preloaded first, removes the block. U435 (h13): `t[4]` then returned
(`dev: t[4] rc=13 dev=0x0`) after `finalize: detachable 1 wakelock 1`,
`OPEN_DEVICE ret 0`, `mailbox_attached 1`. The runtime sent a 48-byte type-0
element and a 128-byte payload; the firmware answered `ERR
vii_handler_layer.cc:247 - Setup is not done yet received a command of type
0.`, and closed the device. The runtime has no `GxpCapi`/`/dev/gxp` strings,
so it does not do the Tachyon handshake itself. Next: capture the runtime's
TPU fd in the harness and map it into GXP (`ALLOCATE_VD`,
`GXP_MAP_TPU_MBX_QUEUE`, wake) after `t[4]`, as stock's tachyon service maps
the DBA service's fd over binder.

**Rev 65 (U429-U431).** U429: `t[4]` and `t[5]` both block in the shared
create, the firmware's mailbox-1 IRQ (153) never fires, and the runtime never
mmaps the device. U430 (corrected): the stock builder's platform word for
gs201 is 1 (zuma is 2), so the harness's `{1,1,path}` was right. U431: the
stock CP3A driver's fops match ours exactly (open/mmap/release/ioctl; no
read/write), so the runtime's failed `read` is not an interface gap; the
block is the runtime's registry mutex (`0xf988c` takes `absl::Mutex::Lock`
on `this+0x58`), and the setup sender is `0x1610cc` (callers
`0x160dd8`/`0x162a20`). The stock dba-service calls `table[2]` with a real
callback (`0x8d10` → `0x9360`), registers a lazy binder service and joins
the pool; the device create is a later client call. The harness's callback only
logs (`harness_cb`) and it calls `t[4]` immediately, so the next experiment
waits for the factory callback (or a bounded delay) before `t[4]` on a boot
whose first client this is.

**Rev 66 (U433).** The 3 s callback wait ran on a fresh boot: the factory
returned (`entry -1 rc=0`, `hal=0xb400...`), `cbwait seen=0` (the callback
never fires in the harness), and `t[4]` still blocked after
`mailbox_attached`; `viiq` has the group, the gate is unchanged. The h11
factory block was the stale boot. The `LD_PRELOAD` first line appears even
when the harness runs, so it is not authoritative. Next: the stock app
service's `t[4]`/`t[5]` call site (the second option struct) and the
runtime thread that holds `this+0x58`.

## 1. Current state (verified 2026-11-14 ~15:45 MST)

- Phone on **slot B**, Arch Linux ARM, root over USB SSH. **Slot B is marked
  successful (`01 06 00 00`, U416)**, so a reset or reboot returns to B. Still
  one change per boot. Stop the modem before every reboot (it is `failed`
  afterwards by design; check `systemctl is-active omamobile-modem`).
- Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`
  (`kernel-2026.11.13`, `36d61a337`, + the TPU series at `7e980b090` + a
  read-only `viiq` debugfs), built in `wt-tpu-stable`, output
  `out-tpu-stable`, pushed to slot B.
- **Firmware: the CP3A image**, 1,039,168 B, sha256
  `7ea9100fc1bd0a6c42f6dd0a5593eeb017fd7b7d629795d9e84aac6c8984ec15`, at
  `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`. The CP2A image is
  kept as `…fw.cp2a` (985,344 B, sha256 `145993a4…`). The GXP firmware is
  `/lib/firmware/gxp_fw_core0` (591,488 B, sha256 `684e3b0e…`), for U414.
- **Chroot: the CP3A HAL pair**, `/var/lib/omamobile-tpu/chroot`:
  `libdarwinn_hal.so` 33,448,672 B (sha256 `6c0bb7dd…`), `libedgetpu_util.so`
  3,587,336 B, `libtachyon_core.so` 1,015,720 B, and the DBA runtime
  `libdarwinn_dba_hal_runtime.so` 3,785,000 B. The CP2A originals are
  `*.cp2a` beside them; the HAL also has `.orig` and `.provider`.
- `omamobile-tpu --json` -> `{"kernel":"…g7e980b090d87-dirty","device":true,`
  `"fw_info":"b7dc1f6a0000000003000000dd6f2d37","transport":"ok",`
  `"spent":false,"setup_proven":false}`; `--gate` -> `ok` on a fresh boot.
- Battery at the owner's **50 % charge limit** (`omamobile-charge-limit.service`).
  Keep it.
- One TPU power-up per boot: **reboot before any second `/dev/edgetpu`
  client.** `omamobile-tpu --gate/--json` uses the KCI door and is safe.
- The last DBA run left no `dev:` return and may still hold the device with
  the firmware wakelock; check `ps` and reboot before the next test.

### 1.1 The DBA route (the new lead)

- The harness is `tools/tpu-hal-harness.c`, preloaded into the chroot's
  `/vendor/bin/edgetpu-run-new`; `edgetpu-run`'s `main` sleeps when
  `TPU_WAIT=1`.
- `MODE=cthread` starts the flow on a pthread from the constructor and returns
  from the constructor, releasing `g_dl_mutex`. `MODE=dev` does the same and
  then calls the table's `t[4]` with the returned HAL.
- `GetDarwinnHalFunctions` (0xf772c) returns a table at `0x393cb8`:
  `t[0]=2`, `t[1]=0xf7738` (init), `t[2]=0xf7764` (factory), `t[3]=0xf78dc`
  (destroy), `t[4]=0xf7900` and `t[5]=0xf7a4c` (device create; HAL, two
  0x18-byte option structs, out pointer), then `t[6]=0xf7b98`, `t[7]=0xf7c70`,
  `t[8]=0xf7f5c` … `t[15]=0xf8868`.
- The factory's options are `{1, 1, "/dev/edgetpu"}`; the service path is
  `n == -1` (16-byte options plus callback/context), **not** `n == 2`. The
  first `MODE=dev` run guarded `n == 2` and never called `t[4]`; fixed.
- `t[4]` with the path options and a zeroed 24-byte second struct reaches:
  `finalize: detachable 1 wakelock 1 context 1073741824`,
  `edgetpu_mailbox_init_vii: pasid 1 mailbox 1`, `OPEN_DEVICE: mailbox_map
  0x2 …`, `OPEN_DEVICE ret 0`, `finalize: kci_finalized ret 0`,
  `mailbox_attached 1 context 1`, then blocks before returning. `viiq` reads
  `group vcid=1 context=1 entries=768`, slot 0 the firmware-info reply
  (`6a1fdcb7 …`). The gate stays `ok`; no setup line.
- The harness log carries `runtime wakelock on fd 12: 0`. The runtime's strings
  contain `Hal::CreatePredictor` (0x70920/0x70aba),
  `Hal::ImportMappableFileForPrecompiledModel` (0x56925),
  `Firmware setup failed for commands[%d]…` (0x58b1f) and the CHECK
  `firmware_wakelock_manager_->RegisterCallbackPair( … firmware_setup_done_ =
  false …) is OK` (0x6f80e). The setup is in this runtime and is gated on the
  firmware wakelock; the device create holds it, so the setup is deferred.

### 1.2 What the earlier routes established (do not repeat)

- **U405:** `entry[1]` hangs even with `/dev` present; not the producer.
- **U406-U408:** the CP3A pair loads; the matched HAL creates a group,
  finalizes and blocks, sending no element.
- **U409-U410:** the shipped `janeiro.ko` has no setup sender
  (`mobile_firmware_setup_buffer` is the image load).
- **U414:** the vendor `gxp.ko` starts core 0 (`Core 0 is alive!`,
  `TOP access from core 0 successful!`); per-boot module.
- **U415:** the TPU+GXP connect once reset the phone; U416 marked slot B;
  U417-U420 the map/wake are safe on a marked slot; U421/U422 the full
  Tachyon chain is up (system servicemanager on `/dev/binder`, vendor
  servicemanager with `LD_PRELOAD=/vendor/lib64/libbinder.so` on
  `/dev/vndbinder`, CP3A app service V3, tachyon, vendor service).
- **U423-U426:** the factory needed init before it, no fork after init, no
  pthread interposers, and no libcutils preload; none of those was the block.
- **U427:** the block was `g_dl_mutex` held by the preload constructor.
- **U428:** `mailbox_attached` is the VII mailbox, not setup; the device create
  holds the firmware wakelock.

## 2. Next steps, in order

### 2.1 Offline: name the setup call (no phone)

In `out/tpu-client/libdarwinn_dba_hal_runtime.so`:

1. Xref `0x58b1f` (`Firmware setup failed for commands…`) and `0x6f80e`
   (`firmware_wakelock_manager_->RegisterCallbackPair…`) to their functions;
   read the conditions around `firmware_setup_done_`.
2. Xref 0x70920/0x70aba (`Hal::CreatePredictor`) and 0x56925
   (`Hal::ImportMappableFileForPrecompiledModel`); find the exported C-API
   entry (a `t[n]` shim or a vtable slot) that reaches them.
3. Map `t[5]` (0xf7a4c -> 0xfa4e4) and the shims `t[6..15]`; name the one that
   releases the firmware wakelock or creates a predictor. Also read the
   factory's virtual slot 4/5 call at 0xf77c0 (the object at `[sp+0x50]`).
4. The stock service
   `out/vendor-chroot-edgetpu/root/vendor/bin/hw/android.hardware.neuralnetworks@service-darwinn-aidl`
   is the call-order oracle: find its `GetDarwinnHalFunctions` xref and the
   table offsets it calls after the factory.

### 2.2 On a fresh boot: one setup attempt

- Reboot cleanly (stop the modem); verify `gate: ok`, `spent:false`.
- Mount the chroot's `/dev` (and `/proc` if `map_base` is needed), point
  `/dev/edgetpu` at `janeiro`.
- Set `$R/tmp/tpu-mode` to the chosen mode (extend `MODE=dev` with the stock
  app service's second option struct when it is known), `TPU_WAIT=1`,
  `LD_PRELOAD=/system/lib64/libhalharness.so`, and run
  `edgetpu-run-new` in the background.
- Read `viiq` while alive, dmesg (`janeiro|finalize|OPEN_DEVICE|setup`), the
  harness log and `omamobile-tpu --json`. **Pass:** a new firmware line or a
  VII element; **stop:** a reset, a second power-up, an oops, or the same
  block after 15 s. Reboot either way.

### 2.3 If the DBA route cannot send setup

Return to the Tachyon/GXP route (U414/U422): the chain is up; the remaining
reset-class step is the TPU+GXP map with the wake, attended, on the charger,
with the log streamed. The oracle is a VII element or a new firmware line.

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
# mount -t proc proc "$R/proc"   # only when map_base is wanted

# The factory (U427)
printf 'cthread' > "$R/tmp/tpu-mode"; touch "$R/tmp/tpu-noalarm"
setsid sh -c "MODE=cthread TPU_WAIT=1 \
  LD_PRELOAD=/system/lib64/libhalharness.so \
  exec chroot $R /vendor/bin/edgetpu-run-new >/var/tmp/h1.log 2>&1" &
sleep 8; grep -aE 'entry|table:|vtable|hal=|thread' /var/tmp/h1.log

# The device create (U428)
printf 'dev' > "$R/tmp/tpu-mode"; printf '1' > "$R/tmp/tpu-hold"
setsid sh -c "MODE=dev TPU_WAIT=1 \
  LD_PRELOAD=/system/lib64/libhalharness.so \
  exec chroot $R /vendor/bin/edgetpu-run-new >/var/tmp/h2.log 2>&1" &
sleep 8
grep -aE 'dev:|entry|vtable|runtime wakelock' /var/tmp/h2.log
cat /sys/kernel/debug/edgetpu/janeiro/viiq
dmesg | grep -iE 'janeiro|finalize|OPEN_DEVICE|setup' | tail -20
omamobile-tpu --json

# Clean reboot (always stop the modem first)
systemctl stop omamobile-modem; systemctl reboot

# Harness rebuild (laptop, pinned clang + bionic from the chroot)
CL=$HOME/.cache/omamobile/toolchain/clang-r596125/bin/clang
C=out/vendor-chroot-edgetpu/root
"$CL" --target=aarch64-linux-android30 -DPROBE_AS_SO -shared -fPIC \
  -nostdlib -fuse-ld=lld -o out/tpu-client/libhalharness.so \
  tools/tpu-hal-harness.c
"$CL" --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
  -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
  -o out/tpu-client/edgetpu-run-new tools/edgetpu-run.c \
  -L"$C/apex/com.android.runtime/lib64/bionic" -L"$C/system/lib64" \
  -L"$C/vendor/lib64" -llog -lc -lm -ldl -ledgetpu_util -ldarwinn_hal
tools/phone-ssh "cat > /var/lib/omamobile-tpu/chroot/system/lib64/libhalharness.so" \
  < out/tpu-client/libhalharness.so
tools/phone-ssh "cat > /var/lib/omamobile-tpu/chroot/vendor/bin/edgetpu-run-new && chmod 755 /var/lib/omamobile-tpu/chroot/vendor/bin/edgetpu-run-new" \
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

- `device/cheetah/TPU-PLAN.md`: rev 66, the plan of record (P0-P6).
- `device/cheetah/TPU-STATUS.md`: U427-U431 at the top, the live status.
- `device/cheetah/TPU-HISTORY.md`: the full log; U427-U431 at the top.
- `device/cheetah/TPU-STOCK-ORACLE.md`: the stock capture runbook.
- `tools/tpu-hal-harness.c`: the in-process DBA harness (`census`, `create`,
  `cthread`, `dev`, `entry`).
- `tools/edgetpu-run.c`: the chroot runner (`TPU_WAIT=1` holds the process).
- `out/tpu-client/libdarwinn_dba_hal_runtime.so`: the DBA runtime (private).
- `out/vendor-chroot-edgetpu/root/vendor/bin/hw/android.hardware.neuralnetworks@service-darwinn-aidl`:
  the table call-order oracle (private).
- `logs/tpu/20261114-cthread-success.log`, `…-dev-t4.log`: the U427/U428
  evidence (private).
- `tools/tpu-setup.py`, `tools/tpu-fwxref.py`, `tools/tpu-check`,
  `tools/tpu-status`: the setup builder/decoder and read-only checks.
- `~/omamobile-kernel/wt-tpu-stable`, `out-tpu-stable`: the kernel and builds.
- `~/omamobile-kernel/gxp-stock/gxp.ko`: the vendor GXP module (private).
- `/var/lib/omamobile-tpu/chroot`: the CP3A vendor chroot (private).

## 6. Do not repeat

- Do not run the DBA factory from the preload constructor; use `MODE=cthread`
  and `TPU_WAIT=1` (U427). The constructor holds `g_dl_mutex`.
- Do not skip the init (`t[1]`) before the factory (`t[2]`) (U423).
- Do not blame Perfetto or the pthread interposers; they are cleared (U426).
- Do not read `mailbox_attached` as setup; it is the VII mailbox (U428).
- Do not expect a stock read/write fop (U431); do not read
  `Hal::CreatePredictor` as the setup sender (typeinfo, U431).
- Check the run log's first line for the `LD_PRELOAD` failure before
  trusting a run; the h10 log has one (U432).
- Do not run a second device client in one boot; `t[4]` holds the firmware
  wakelock. Reboot.
- Do not guard `MODE=create` on `n == 2`: the service path is `n == -1`.
- Do not retry `entry[1]` (U405), the element-code sweep (U273), the KCI 15/16
  payload sweeps (U376-U380) or the KCI 6 route (U349).
- Do not use `tests/packages` as a TPU signal: its two Bun-host failures are
  environmental (U401).
- Do not claim G0 passed; U400 is a partial capture on a `user` build.
- Do not preload `libpropsshim.so` into servicemanager (U415).
- Do not read `AServiceManager_addService` as an `AStatus*`; this libbinder
  returns `binder_status_t` (-129 is a code).
