# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-15, rev 84.** Read this first in a new context, then `AGENTS.md` and
`device/cheetah/TPU-PLAN.md` (the plan of record, rev 84). The live status is
`device/cheetah/TPU-STATUS.md` (newest first); the evidence is
`device/cheetah/TPU-HISTORY.md`.

**The goal is not met: no model has run on the TPU and no inference is
claimed.** The transport, the firmware load and the userspace chain all work.
The firmware's one-time setup gate is the only blocker, and it is closed for
every AP-side producer we have found: the CP3A HAL, the TFLite delegate, the
DBA service and our own elements.

## 0. What changed in rev 84 (read this before trusting rev 83)

1. **The element's `+12` word is not the setup type.** U461's own dmesg shows
   the firmware logging `Setup is not done yet ... type 0` for the `+12=1`
   element. The A17 HAL's genuine type-5 command also prints type 0. The
   gate's `%d` is firmware state, not the payload's union type.
2. **`0x14140000` is not a status.** `struct edgetpu_vii_response_element` is
   `{u64 seq; u16 code; u8 reserved[6]; u64 retval}`. `0x14140000` is bytes
   12-15, inside `reserved`; `retval` was 0. Stop reading response padding.
3. **The setup payload is right.** `setup-t1-vec.bin`'s three scratch ranges
   are exactly the firmware `ImageConfig`'s three IOMMU mappings, with the
   right sizes (`CONFIG_TO_SIZE` page order 0xc → 16 MB, 4 → 64 KB, 4 → 64 KB).
4. **The HAL's real command is decoded** (U462): root 20, vtable 10, fields
   `[8, 7, 12]`, union type as a **u8 at table `+7`**, vector at `+8`, union
   table at `+12`. Our builder's 4-byte slot layout puts the type at `+8`,
   where the firmware looks for the vector; `--hal-layout` now fixes that.
5. **The setup handler is at `0x100c16f0`, not `0x100c16c0`.** Its Thumb
   pointer `0x100c16f1` sits in two vtables at `0xe5410`/`0xe54e4`. The old
   Ghidra work decompiled 0x30 bytes early; that is why no caller was found.
6. **The setup byte's only literal store is a constructor that clears it**
   (`0x100ba2b8`, `strh.w r7, [r4, #0x158]`, `r7=0`). The setter uses a
   computed offset or a struct copy; a byte scan will not find it.
7. **A boot unit owns the boot's single TPU power-up** (U463): see §2.

## 1. Current state (2026-11-15 ~17:20)

- Phone on **slot B**, Arch Linux ARM, root over USB SSH; slot marked
  (`01 06 00 00`, U416).
- Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty` (`kernel-2026.11.13`,
  `36d61a337`, + the TPU series at `7e980b090` + a read-only `viiq` debugfs),
  built in `~/omamobile-kernel/wt-tpu-stable`, output `out-tpu-stable`.
- Firmware: CP3A `edgetpu-janeiro.fw`, 1,039,168 B, sha256
  `7ea9100fc1bd0a6c42f6dd0a5593eeb017fd7b7d629795d9e84aac6c8984ec15`, at
  `/usr/lib/firmware/updates/google/`. CP2A kept as `…fw.cp2a`.
- Chroot `/var/lib/omamobile-tpu/chroot`: CP3A HAL 33,448,672 B,
  `libedgetpu_util.so` 3,587,336 B, `libtachyon_core.so` 1,015,720 B,
  `libdarwinn_dba_hal_runtime.so` 3,785,000 B, `libgxp.so` 2,012,912 B.
- `omamobile-tpu.service` is **active** and holds `/dev/edgetpu`; the phone is
  in its normal state (unit unmasked, `tpu-hold` running).
- Battery at the owner's **50 % charge limit**, on the charger.
- Tools on the phone: `/root/tpu-exec.py`, `/root/edgetpu-run-seq` and the
  payloads in `/var/lib/omamobile-tpu/chroot/vendor/etc/` (`hal-sync.bin`,
  `setup-hal-t1.bin`, `setup-hal-t5.bin`, `setup-t1-vec.bin`).

## 2. The one-power-up rule and the boot unit (U463)

The PSM allows exactly **one** TPU power-up per boot: the first
`/dev/edgetpu` opener powers the island, and a second open wedges it (U381).
`omamobile-tpu.service` opens it at boot (`tpu-hold`) and is also the only
thing that runs `modprobe janeiro` (the module is blacklisted in
`vendor/modprobe.d/omamobile-tpu.conf`).

Consequences, all measured:

- While the unit is active, a manual client is the second opener; it hangs.
- Masking the unit and rebooting leaves **no `/dev/janeiro`**: nothing loaded
  the module. A hand `mknod /dev/janeiro c 505 0` gives a node whose open
  succeeds but whose `wakelock` and `create_group` return -1. That is not a
  firmware failure.
- The experiment sequence is therefore: `systemctl stop` + `mask`, reboot,
  `modprobe janeiro`, wait for `/dev/janeiro`, then run the client as the
  first opener. Restore with `unmask` + `start`.

Product note: a boot service that holds the device open means no userspace
TPU client can ever be the first opener. If the unit is kept, it must not hold
`/dev/edgetpu`; it should load the module, create the links and exit. Record
this before changing the package.

## 3. The gate: what it is and what it is not

The firmware refuses every VII command before dispatch:

```
edgetpu janeiro: ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of type 0.
```

Measured:

- Our element with the setup payload, the HAL's own 128-byte type-5 sync, the
  delegate's command and the DBA's sync all print the same line.
- The payload is read first: an unmapped iova is a firmware Data Abort and
  reload (U455). Never probe with an unmapped address.
- KCI codes 0-14, 15/16, 17-31 and 6 (all payload shapes and size classes
  14-16) do not open it.
- The real OPEN_DEVICE (`first_open=1`, vcid 1) is accepted and does not open
  it.
- `adopt_running_fw` has nothing to adopt: GSA reports INACTIVE at probe.

So the setup is either a producer we have not named, or a step of the
firmware's own init that our load path does not satisfy.

## 4. Next steps, in order

### N1 (offline, no phone): the handler and its dispatch

`logs/tpu/ghidra/DumpSetupHandler.java` already sets Thumb mode and
decompiles `0x100c16c0`. Change the entry to **`0x100c16f0`** and the range to
`0x100c16f0..0x100c1988`, then:

1. Decompile it; record every field it reads (the global scratch list, the
   completion byte, the earlier `+0x158` word).
2. Find the object whose vtable is the table at `0xe5398`/`0xe54bc` (the one
   holding `0x100c16f1`); its index is the command number.
3. Find the `+0x159` setter with the decompiler (register-offset store), not
   with a byte scan.

**Pass:** the trigger and the object fields. Then N4.

### N2 (one boot): the four-payload sweep

Use R2 from the plan, then:

```sh
R=/var/lib/omamobile-tpu/chroot; export R
TPU_TIMEOUT=30 \
PRELOAD="/system/lib64/libnosid.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so" \
TPU_UID=0 TPU_GID=0 \
  /root/tpu-exec.py run /vendor/bin/edgetpu-run-seq seq \
  /vendor/etc/hal-sync.bin /vendor/etc/setup-hal-t1.bin \
  /vendor/etc/setup-t1-vec.bin /vendor/etc/setup-hal-t5.bin
dmesg | grep -aE 'vii-elem|vii-payload iova|Setup is not done|No global|too small|already done' | tail -40
```

The `seq` mode sends one element per file in one group and one power-up, and
keeps the process alive so the driver's payload dump can read the mappings.
`hal-sync.bin` is the HAL's own command: if the gate's `%d` becomes 5, the
`%d` is the payload type after all; if it stays 0, the gate is state.

`tpu-exec.py` takes the mode word **before** the files. Without it the binary
falls through to its HAL path and prints `create device status: 13`. It also
rebuilds the environment from its own knob list, so `SEQ_*` and `TYPE12` do
not reach the target; the defaults (code 1, `+10` 0x0b, `+12` 0, hold 3 s) are
what runs. Add them to the list before relying on them.

### N3 (offline build, one boot): the kernel's parsed `ImageConfig`

Add a read-only debugfs file that prints `privilege_level`,
`num_iommu_mapping` and each `{tpu_addr, size, phys}` the driver parsed from
the firmware header, and compare it with the plan's §2.3 table. If the parse
is shifted, the firmware's global scratch is unmapped even though its code
runs, and the gate is a symptom of the load, not a missing command.

### N4/N5

N4 runs the single winner alone. N5, the stock slot-A oracle, stays last: it
needs a debuggable stock build or a second phone, and the 2026-11-14 attempt
was a `user` build with no adb root. Do not ask for slot A without one.

## 5. Commands that work (and the traps)

```sh
# state (safe; KCI door only)
tools/phone-ssh --fresh 'uname -r; cut -d" " -f1 /proc/uptime; omamobile-tpu --json'
tools/phone-ssh --fresh 'cat /sys/class/power_supply/max170xx_battery/capacity'

# stop the modem before a reboot; it ends "failed" by design after ~40 s
tools/phone-ssh 'systemctl stop omamobile-modem'
tools/phone-ssh 'sync; systemctl reboot'

# the chroot view (after a reboot the bind mounts are gone)
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "mountpoint -q $R/dev || mount --bind /dev $R/dev; \
  mountpoint -q $R/proc || mount -t proc proc $R/proc; \
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc; \
  ln -sfn janeiro $R/dev/edgetpu; ln -sfn janeiro $R/dev/edgetpu-soc"

# build the runner (laptop, Android clang + the chroot's bionic)
CL=~/.cache/omamobile/toolchain/clang-r596125/bin/clang
C=out/vendor-chroot-edgetpu/root
$CL --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
    -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
    -o out/tpu-client/edgetpu-run-seq tools/edgetpu-run.c \
    -L$C/apex/com.android.runtime/lib64/bionic -L$C/system/lib64 -L$C/vendor/lib64 \
    -llog -lc -lm -ldl -ledgetpu_util -ldarwinn_hal

# payloads
python3 tools/tpu-setup-payload.py --out out/tpu/setup-t1-vec.bin
python3 tools/tpu-setup-payload.py --hal-layout --type 1 --out out/tpu/setup-hal-t1.bin
```

Traps: `pkill -f "[e]dgetpu-run"` needs the bracket or it kills the remote
shell; `tpu-exec.py` needs `R` exported; `grep -q` under `pipefail` SIGPIPEs
the writer (use `grep -c`); tracefs is `/sys/kernel/tracing`.

## 6. Do not repeat

- Element code / `+10` / `+12` sweeps; the flatbuffer-shape sweep.
- KCI 6 (any class), KCI 15/16, KCI 17-31 sweeps.
- KCI OPEN_DEVICE as the setup producer.
- The DBA service, the HAL's `Setup`, the Tachyon core as setup producers.
- The app-service permission and binder-domain theories (the delegate reaches
  the firmware).
- `adopt_running_fw` (GSA state 0).
- Reading the VII response's reserved bytes as a status.
- Ghidra at `0x100c16c0` (the entry is `0x100c16f0`).
- A manual TPU client while `omamobile-tpu.service` is active.
- `mknod /dev/janeiro` instead of `modprobe janeiro`.

## 7. Definition of done

A real compiled model runs on the TPU and its output matches the CPU
reference; `omamobile-tpu --selftest` exits 0 and the marker
`/var/lib/omamobile/tpu-setup-proven` exists; `TPU-STATUS.md`,
`TPU-HISTORY.md`, this file and `docs/DEVICES.md` name the model, its hash,
`uname -r` and the date; `tools/pr-check` passes; no identifiers or vendor
blobs are committed.
