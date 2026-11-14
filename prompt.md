# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-14, rev 60.** Read this first in a new context. Then read
`AGENTS.md`, `device/cheetah/TPU-PLAN.md` (rev 60, the plan of record) and
`device/cheetah/TPU-STATUS.md` (the newest U-records). The full experiment log
and the archived rev 50 plan are in `device/cheetah/TPU-HISTORY.md`. The stock
Android capture runbook is `device/cheetah/TPU-STOCK-ORACLE.md`.

**The goal is not met yet: no model has run on the TPU, and no inference is
claimed.** The transport is alive, the stock HAL now reaches device creation,
and the one-time firmware setup is still the wall.

## 1. Current state (verified 2026-11-14 08:36 UTC)

- Phone on **slot B**, Arch Linux ARM, root over USB SSH.
- Kernel: `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`
  (`kernel-2026.11.13`, `36d61a337`, plus the TPU series at `7e980b090` and a
  local read-only `viiq` debugfs). Built in `wt-tpu-stable`, output
  `out-tpu-stable`, 1830 modules. It was pushed to slot B on 2026-11-14 and the
  phone rebooted into it.
- `omamobile-tpu --gate` -> `gate: ok (fw_info=5ea287640000000003000000cf532c20)`.
  `--json` reports `device: true`, `transport: "ok"`, `spent: false`,
  `setup_proven: false` at a fresh boot.
- Firmware: the CP3A factory image's `edgetpu-janeiro.fw`, 985,344 B, at
  `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`. The `updates/` path
  shadows the base path (U378). The 1,038,272 B A17 image from `out/tpu` is
  **not** the firmware this stock/factory pair uses.
- Charge limit: `omamobile-charge-limit.service` is active; battery
  `/sys/class/power_supply/max170xx_battery/capacity` = 48, charger
  `inhibit-charge`. Keep the 50% limit exactly as it is.
- Modem: the push stopped it first. The post-push boot may have started it
  again (device-cheetah 0.1.43+ starts it at boot); check
  `systemctl is-active omamobile-modem` before the next reboot and stop it
  (about 40 s, ends as "failed", removes `/var/lib/omamobile/modem-up`).
- The boot's one TPU power-up has been spent by the stock-HAL device test in
  section 3. **Reboot before any further `/dev/edgetpu` client.** The
  `omamobile-tpu --gate` uses the KCI door, not the device, and stays safe.

## 2. What was established on 2026-11-14 (U403/U404)

### 2.1 The stale chroot harness was the `cannot open hal` error

`/var/lib/omamobile-tpu/chroot/vendor/bin/edgetpu-run` was built on 2026-11-06
(11,824 B), before the `hal` mode existed. `edgetpu-run hal` therefore fell
through to the model path and tried to open a file literally named `hal`:
`cannot open hal`. The `mmap fd -1` lines before it were the runtime's own
startup, not a HAL failure.

The current harness (`tools/edgetpu-run.c`) builds to 72,432 B and is installed
in the chroot as `/vendor/bin/edgetpu-run-new`. Keep the stock name
`/vendor/bin/edgetpu-run` untouched for the older history commands; use
`edgetpu-run-new` for the HAL work.

Build command (laptop, Android clang, bionic from the vendor chroot):

```sh
CL=$HOME/.cache/omamobile/toolchain/clang-r596125/bin/clang
C=out/vendor-chroot-edgetpu/root
"$CL" --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
  -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
  -o out/tpu-client/edgetpu-run-new tools/edgetpu-run.c \
  -L"$C/apex/com.android.runtime/lib64/bionic" -L"$C/system/lib64" -L"$C/vendor/lib64" \
  -llog -lc -lm -ldl -ledgetpu_util -ldarwinn_hal
```

Copy it in with:

```sh
tools/phone-ssh --fresh 'cat > /var/lib/omamobile-tpu/chroot/vendor/bin/edgetpu-run-new && chmod 755 /var/lib/omamobile-tpu/chroot/vendor/bin/edgetpu-run-new' \
  < out/tpu-client/edgetpu-run-new
```

### 2.2 The stock HAL table is reachable

`chroot $R /vendor/bin/edgetpu-run-new hal` prints:

```
hal table 0x... version 4
  [0] 0x4
  [1] 0x...  off 0x16946f8
  [2] ...       off 0x16947fc
  [3] ...       off 0x1694828
  ...
  [20] ...      off 0x1695180
  [21..23] garbage (past the table)
```

`GetDarwinnHalFunctions` is at `0x16946ec`, 12 bytes: it returns the static
table at `0x22b79a8`. The AIDL service's path is `entry[1]` (create
`LibDarwinnHal`, an out pointer) followed by `entry[3]` (initialize with the
device config). `entry[1]` disassembles at `0x16946f8`: it allocates 0xd0
bytes, calls helpers, returns status in `w19`. `entry[3]` disassembles at
`0x1694828`; it takes the config and an out pointer and returns status.

### 2.3 `/dev/edgetpu` was missing inside the chroot

The stock HAL opens `/dev/edgetpu`. The chroot had no `/dev` mount, so
`entry[3]` answered:

```
INTERNAL: This root process failed to open /dev/edgetpu. Error: No such file or directory.
entry[3]: 2
entry[3] out 0x0
```

The mainline driver creates `/dev/janeiro` (char 505:0); after the boot the
host also had `/dev/edgetpu -> janeiro` and `/dev/edgetpu-soc -> janeiro`.
Fix (not persistent across a reboot):

```sh
R=/var/lib/omamobile-tpu/chroot
mountpoint -q "$R/dev" || mount --bind /dev "$R/dev"
ln -sfn janeiro /dev/edgetpu
ln -sfn janeiro /dev/edgetpu-soc
```

Also keep the chroot's runtime-library links pointing into the chroot, not at
laptop paths:

```sh
ln -sfn /system/lib64/liblog.so      "$R/vendor/lib64/liblog.so"
ln -sfn /apex/com.android.runtime/lib64/bionic/libc.so "$R/vendor/lib64/libc.so"
ln -sfn /apex/com.android.runtime/lib64/bionic/libm.so "$R/vendor/lib64/libm.so"
ln -sfn /apex/com.android.runtime/lib64/bionic/libdl.so "$R/vendor/lib64/libdl.so"
```

The `linker: Warning: failed to find generated linker configuration from
"/linkerconfig/ld.config.txt"` line is harmless.

### 2.4 The stock HAL now creates a real VII group

With `/dev/edgetpu` present:

```sh
timeout 25 chroot $R /vendor/bin/edgetpu-run-new halcall device 15
```

prints the runtime's setup:

```
runtime wakelock on fd 3: 0
ioctl fd 3 req 0x4014ed06 -> 0 attr cmdq_kb 24 rspq_kb 12 cmd 48 rsp 24 flags 0x38
ioctl fd 3 req 0x4008ed05 -> 0 event_id 0 efd 4
ioctl fd 3 req 0xed08 -> 0
...
watch: cq 0xffff... rq 0xffff... 0x6487a25e 0x0 0x3 0x202c53cf ...
```

and the driver logs:

```
KCI tx code 9 ... OPEN_DEVICE ret 0
finalize: kci_finalized ret 0
finalize: mailbox_attached 1 context 1
```

While that client is alive, `/sys/kernel/debug/edgetpu/janeiro/viiq` reads:

```
group vcid=0 context=1 entries=768
0000: 6487a25e 00000000 00000003 202c53cf 00000000 00000000 00000000 00000000
0001: 00000000 ...
```

So `entry[3]` with `{1, 1, "/dev/edgetpu", 0, -1}` does create the group and
fill its command queue. `entry[3]` itself does not return (the harness's hold
after the call is never reached); run it in the background and read `viiq`
while it is alive. When the client dies the group is removed, so `viiq` is
empty afterwards; that is not a failure.

The first command's words contain the **A14** build id `0x6487a25e`, while the
phone's firmware is the CP3A A17 (`fw_info=0x5ea28764...`). Do not swap the
firmware or the runtime on that observation alone. It may be the HAL's own
build id, a stale runtime constant, or a response written into the queue. The
next capture must dump the full 48-byte payload and the response queue, not
just the first 32 bytes.

The firmware still refuses the command with the setup gate:
`Setup is not done yet ... type 0` (`0xf000009`), and `setup_proven` is false.

### 2.5 `entry[1]` was never retried with `/dev` present

`halcall init` (entry[1] then entry[3]) hung before the `/dev` fix, with no
KCI traffic: it was failing before it could open the device. It has **not**
been retried since `/dev` was mounted. That retry is the first next step. If
`entry[1]` is the firmware-setup producer, the gate should change; if it still
hangs, instrument it rather than repeating it.

### 2.6 The kernel `viiq` debugfs

The read-only `viiq` file was added to
`~/omamobile-kernel/wt-tpu-stable/drivers/edgetpu/edgetpu-fs.c`. It walks the
groups with the driver's own macro:

```c
struct edgetpu_device_group *group;
struct edgetpu_list_group *l;

mutex_lock(&etdev->groups_lock);
etdev_for_each_group(etdev, l, group) {
	...
	mem = &group->vii.cmd_queue_mem;
	...
}
mutex_unlock(&etdev->groups_lock);
```

The wrapper is `struct edgetpu_list_group` (`list` + `grp`); the macro order is
`etdev_for_each_group(etdev, l, g)`. It is uncommitted in the kernel worktree,
like the rest of the bring-up series; do not commit it to this repository.
The `cmdq` file remains the KCI queue dump.

## 3. Next steps, in order

**Do them on a fresh boot, one device client per boot.** The current boot's
power-up is spent by the U404 device test.

1. **Clean up and reboot.** Kill any stray client, check
   `systemctl is-active omamobile-modem`, stop it if active, then
   `systemctl reboot`. Wait for SSH, then verify `uname -r`, the gate and
   `spent: false`.

2. **Re-establish the chroot device view** (section 2.3), then run:

   ```sh
   R=/var/lib/omamobile-tpu/chroot
   timeout 30 chroot "$R" /vendor/bin/edgetpu-run-new halcall init \
     > /var/tmp/halinit4.log 2>&1; echo RC=$?
   tail -30 /var/tmp/halinit4.log
   ```

   Read `viiq`, the gate and dmesg immediately. Expect either the
   `entry[1]`/`entry[3]` status lines with a created group, or a hang
   (RC=124). **Pass:** the gate clears, or `viiq` shows a different first
   element and dmesg shows a different firmware answer. **Stop:** a reset,
   a second power-up, or an oops. **Rollback:** reboot; no write to slot B.

3. **If `init` hangs:** do not repeat it in the same boot. On the next boot,
   run the same `init` with `strace`/gdb absent? (the chroot has gdb 16 at
   `/usr/bin/gdb` per U361) or disassemble `entry[1]`'s callees at
   `0x152de64` and `0x156a25c`; the 0xd0-byte object is the HAL's client.
   Try `halcall call 1 0` and `call 3 <config>` only with a stated
   hypothesis, one per boot. The table entries [2]..[20] are unexplored;
   the setup producer may be one of them.

4. **Capture the full setup path.** Run the `device` mode in the background
   (`setsid sh -c 'timeout 300 chroot ... halcall device 300' >/dev/null 2>&1 &`),
   read `viiq` and the response queue while alive, and save the 48-byte
   element. Then kill the client and reboot. Replay the element with the
   harness's `setup`/`mapped` modes on a fresh boot, one element per boot.

5. **First inference.** Use the delegate path
   `chroot $R /vendor/bin/edgetpu-run-new /vendor/model.tflite` with
   `out/a17-edgetpu/earcheek_classifier.tflite` (or a small compiled model),
   then `tools/tpu-acceptance` / `tools/tpu-exec.py`. Only a real inference
   writes `/var/lib/omamobile/tpu-setup-proven`.

6. **Product.** `omamobile-tpu` selftest exits 3 until the marker exists; the
   package's gate must not claim setup. Update TPU-PLAN/STATUS/HISTORY with
   the result, date and `uname -r`.

## 4. Commands you will need

```sh
# Phone
tools/phone-ssh --fresh 'uname -r; omamobile-tpu --gate; omamobile-tpu --json'
tools/phone-ssh --fresh 'cat /sys/class/power_supply/max170xx_battery/capacity'

# Kernel (stable base + TPU series + viiq)
KERNEL_DIR=$HOME/omamobile-kernel/wt-tpu-stable \
KERNEL_OUT=$HOME/omamobile-kernel/out-tpu-stable bin/omamobile kernel
KERNEL_DIR=$HOME/omamobile-kernel/wt-tpu-stable \
KERNEL_OUT=$HOME/omamobile-kernel/out-tpu-stable bin/omamobile modules
DEVICE=cheetah KERNEL_OUT=$HOME/omamobile-kernel/out-tpu-stable bin/omamobile images
KERNEL_OUT=$HOME/omamobile-kernel/out-tpu-stable bin/omamobile push

# Reboot safely
tools/phone-ssh --fresh 'systemctl stop omamobile-modem; systemctl reboot'
```

`bin/omamobile push` reads `$KERNEL_OUT/images` and runs `modules-push` when
the tarball checksum differs; it ends in `reboot-to` and therefore stops no
unit. Stop the modem first. The push's module-marker mismatch line is expected
for a rebuilt `-dirty` release; the modules are still staged.

## 5. Safety and privacy

- Only `boot_b`, `init_boot_b`, `vendor_boot_b`, `vendor_kernel_boot_b`,
  `dtbo_b` and `userdata` are ours, through the named tools. Never touch
  bootloader, radio, `devinfo`, `persist`, `efs*`, `modem*`, `vbmeta`.
- Never weaken the storage guard; never mount Android partitions read-write.
- Never `rmmod` the AoC modules; never `rmmod`/`insmod` `janeiro` (U382).
- One TPU power-up per boot: after any device client, reboot before another.
- Stop the modem before a reboot/push; `systemctl reboot` is the clean way.
- The modem/NV backups, the stock capture, the factory image and the vendor
  chroot are private: never commit, paste or copy them. The phone's serial,
  IMEI, MACs and SSIDs are not for public copy.
- The 50% charge limit stays; do not change `omamobile-charge-limit`.
- Announce display, brightness, haptics, shell restarts and reboots before
  running them.

## 6. Files

- `device/cheetah/TPU-PLAN.md`: rev 60, forward plan.
- `device/cheetah/TPU-STATUS.md`: U400-U404, the live status.
- `device/cheetah/TPU-HISTORY.md`: full log and the archived rev 50 plan.
- `device/cheetah/TPU-STOCK-ORACLE.md`: the stock-Android capture runbook;
  G0 is partial and blocked on a debuggable stock or a second phone.
- `tools/edgetpu-run.c`: harness modes `hal`, `halcall init|device|call`,
  `raw`, `setup`, `mapped`, `gate2`, etc.
- `/var/lib/omamobile-tpu/chroot`: stock HAL, runtime, `edgetpu-run-new`.
- `~/omamobile-kernel/wt-tpu-stable`: kernel worktree (uncommitted TPU
  bring-up + `viiq`).
- `~/omamobile-kernel/out-tpu-stable`: kernel/modules/images.
- `~/omamobile-backups/tpu-stock-20261114`: the private partial G0 capture.
- `~/omamobile-backups/nv/cheetah-tpu-g0-return-20261114`: private NV backup.

## 7. Do not repeat

- Do not read `cannot open hal` as a HAL load failure; check the harness
  binary and its modes first.
- Do not run `halcall` without `/dev` mounted and `/dev/edgetpu` present.
- Do not read `viiq` after the client exits and call it empty.
- Do not swap firmware because the HAL's first word is A14's build id.
- Do not start a second device client in one boot.
- Do not retry `halcall init` in the same boot after it hangs.
- Do not use `tests/packages` as a TPU signal: its two Bun-host failures are
  environmental (see STATUS/U401).
- Do not claim G0 passed; U400 is a partial capture on a `user` build.
