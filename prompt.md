# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-16, rev 109.** Read `AGENTS.md`, then `device/cheetah/TPU-PLAN.md`
(plan of record). Live status: `device/cheetah/TPU-STATUS.md` (newest first).
Evidence: `device/cheetah/TPU-HISTORY.md` (U551-U560 are this session's).

**The setup is reproducible.** Two things were wrong, and neither was the
device-side translation the last handoff suspected: a VII payload is read at
its **physical** low-DRAM address (the driver's `kci_lowmem` page is the one
place userspace can get one), and the element's code must be **0** (code 5 is
the CopyData command, which CP3A refuses with status 12). With both, the type-5
setup returns status 0, and the firmware dispatches later commands to their
real handlers: a field-1 type 1 given a setup-shaped payload read address 0 and
reset the A32 (U560). The 16 MiB scratch at `0xfe000000` stays an **iova**
mapped with `EDGETPU_MAP_BUFFER`; only the payload address is physical.

**No model has run and no inference is claimed.** S1/S2 are done, S3a (which
type does what) is measured, and the next step is a valid payload for a real
command type.

## 1. The state in one screen

| Works | Evidence |
| --- | --- |
| Power-up, GSA firmware load (CP3A `7ea9100f…`, 925724637), KCI 11/2/5 | dmesg |
| KCI OPEN/CLOSE/GET_USAGE, VII create/finalize, map/sync, submit/response | `tpu-vii` runs |
| **Setup accepted (status 0)** with element code 0 and a physical payload | U555, U559, U560 |
| The setup commits: a later type is dispatched to its handler | U560 |
| The 16 MiB scratch at `0xfe000000` (iova) | U557, U560 |
| Field-1 type: 5 = setup, 2 = CopyData (unsupported), 1 = a real handler | U556, U560 |

| Does not work | Evidence |
| --- | --- |
| A payload at a mapped iova | U551-U554 (reads zeros/garbage) |
| Element code 5 (CopyData), or any code but 0 for the setup | U555 |
| A setup-shaped payload for type 1 | U560: reads address 0, resets the A32 |
| Types 3/4/6/7 | not reached after the reset |
| A model load, an invoke, an inference | nothing valid sent yet |

## 2. Boot and run protocol (one power-up per boot)

```sh
tools/phone-ssh 'sync; systemctl reboot'      # announce it; stop the modem first
# wait for a fresh SSH with uptime < 120 s (retry `true`; sshd lags)
tools/phone-ssh 'modprobe janeiro; while [ ! -e /dev/janeiro ]; do sleep 0.3; done; chmod 666 /dev/janeiro'
CH=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "mount --rbind /dev $CH/dev; mount --rbind /proc $CH/proc;
  mount --rbind /sys $CH/sys; ln -sfn janeiro /dev/edgetpu;
  ln -sfn janeiro $CH/dev/edgetpu"
```

`mount --rbind /sys` matters: a plain bind does not carry the debugfs
submount, and the client's `kci_payload`/`kci_lowmem` opens fail with ENOENT.
A second open in the same boot gets `EBUSY` (`K1: power-up 2 refused`), and a
firmware data abort resets the A32, so **one protocol experiment per boot**.

Client build (on the laptop):

```sh
CL=~/.cache/omamobile/toolchain/clang-r596125/bin/clang; C=$PWD/out/vendor-chroot-edgetpu/root
$CL --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
  -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
  -o out/tpu-client/tpu-vii tools/tpu-vii.c \
  -L$C/apex/com.android.runtime/lib64/bionic -L$C/system/lib64 -L$C/vendor/lib64 -llog -lc
```

Deploy the binary to `$CH/vendor/bin/tpu-vii` and `tools/tpu-exec.py` to
`/root/tpu-exec.py`; `tpu-exec.py` only passes the `VII_*` variables on its
whitelist, so add a new one there or it is silently dropped.

The reference run (setup only):

```sh
tools/phone-ssh "cd /root; R=$CH TPU_UID=0 TPU_TIMEOUT=200 VII_PHYS=1 \
  VII_SETUP_CODE=0 VII_BLOB=0 VII_HOLD=10 timeout 220 /root/tpu-exec.py run \
  /vendor/bin/tpu-vii /vendor/etc/vii/setup-fe-16m.bin"
```

Expect `vii: setup provisioned at phys 0x…`, `rsp … status 0`, `vii: setup
accepted (status 0)`. A second setup answers 12 and logs `Setup is already
done`; a type-2 command answers 12 and logs CopyData — that is how to confirm
the setup committed.

## 3. What the protocol has measured

- **Element**: 48 bytes, code (u32) at +8 (**0**), priority byte +10 = 11,
  payload address at +16 and +32, size at +24/+40.
- **Addresses**: the element's payload is read at its **physical** address.
  `VII_PHYS=1` writes the file to `/sys/kernel/debug/edgetpu/janeiro/kci_payload`,
  writes `4096` to `kci_lowmem`, reads the phys back and submits from it. The
  scratch (`0xfe000000`, 16 MiB) is an **iova** mapped with
  `EDGETPU_MAP_BUFFER`; the payload and the scratch use different spaces.
- **Payload**: FlatBuffer; the root table is at `0x14`, the vtable at `0x0a`,
  **field 1 (the gate's type) is the byte at `0x1b`**. The setup payload's
  field 2 is the scratch list (count at 52, `{u64 base @56, u64 size @64}`).
- **Types**: 5 = setup; 2 = CopyData (CP3A rejects it, status 12); 1 = a real
  handler that null-derefs on the setup payload. 3/4/6/7 unknown.
- **Responses**: 24 bytes per slot; word 0 is the seq, word 2 is the status.
  **Zero the slot before the doorbell and wait 5 ms after the seq matches**:
  the queue is not zeroed between boots and a stale slot can echo the new seq
  (U559).
- **Firmware MPU windows** (from the type-1 abort backtrace): code
  `[0x0FF00000, 0x0FF06D40]`, host buffers `[0x11040000, 0xFFFFFFC0]`,
  `[0x10100000, 0x103FFFC0]`, `[0x11000000, 0x1103FFC0]`; build
  `pro_tpu_20260603.0.0`, CL 925724637.

## 4. Next steps, in order

1. **Type 1 with a valid payload.** Disassemble the type-1 handler from the
   gate's jump table (`0x10003360`) and read which fields it parses. The crash
   was a read of address 0 (DFAR 0) at the abort vector `0x0FF02C98`.
2. **Map the remaining types**: 3, 4, 6 and 7, one per boot, with a payload
   whose fields are zero; a handler that logs names itself, a crash names its
   type too. Never send a setup-shaped payload to a type that parses a pointer.
3. **The graph**: the chroot already holds `mini-fc-u8.tflite`,
   `ssd_edgetpu.tflite`, `detect.tflite`, `libedgetpu_tflite_compiler.so` and
   the vendor runtime. Compile a model, place it in the scratch, and have the
   load type's payload name it.
4. **Invoke and compare** against a CPU reference (`mini-fc-cpu.bin` if it is
   still there), then the vendor HAL (`tools/edgetpu-run.c`, route C) and the
   `omamobile-tpu` service.

## 5. Do not repeat

- **Do not send a payload at an iova**; only `kci_lowmem`'s physical page is
  read. `VII_BLOB`/`VII_COPY` mappings are not a payload path.
- **Do not use element code 5** for the setup (CopyData, status 12); code 0.
- **Do not patch `0x1c`** for the type; field 1 is `0x1b`.
- **Do not trust a response without zeroing the slot first.**
- **Do not run two protocol experiments in one boot**, and do not power-cycle
  the TPU: one open per boot, and a failed one spends it.
- **Do not claim an inference until one runs.** No model has run.
- **Do not leave the phone changed**: `systemctl unmask omamobile-tpu`, restore
  the modem (`rm /var/lib/omamobile/modem-bringup-started` if needed,
  `systemctl start omamobile-modem`), check `dmesg | grep ufshcd_err_handler`,
  battery above 15 %.
- **Slot B is marked; keep resets few. Stop the modem before every reboot and
  announce screen effects.**

## 6. Where things are

- `device/cheetah/TPU-PLAN.md`, `TPU-STATUS.md`, `TPU-HISTORY.md`,
  `TPU-STOCK-ORACLE.md`.
- `tools/tpu-vii.c` (the client), `tools/tpu-exec.py` (env whitelist),
  `tools/tpu-setup-payload.py`, `tools/tpu-typesweep.c`, `tools/tpu-dis.py`,
  `tools/tpu-xref.py`, `tools/edgetpu-run.c`, `tools/tpu-dba-client.c`.
- `logs/tpu/s3a-u551a…u560a-20261116.log` (this session's runs).
- Driver: `~/omamobile-kernel/wt-tpu-stable/drivers/edgetpu/` (`edgetpu-fs.c`
  has the `kci_payload`/`kci_lowmem` debugfs pair and the phys read-back;
  `edgetpu-google-iommu.c` is instrumented).
  Build with `make -C ~/omamobile-kernel/wt-tpu-stable
  O=~/omamobile-kernel/out-tpu-stable ARCH=arm64 LLVM=1 M=drivers/edgetpu
  modules` and the pinned clang on `PATH`; the `.ko` lands in the source tree.
- Chroot: `/var/lib/omamobile-tpu/chroot` (private; models under `vendor/etc`,
  `libedgetpu_tflite_compiler.so` under `vendor/lib64`).
