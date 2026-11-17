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

**No model has run and no inference is claimed.** S1/S2 are done and the type
map is measured (U561): **3 registers a graph**, **4 uses a registration
handle**, **6 returns 0**, 1 and 7 crash, 2 is CopyData. The next step is type
3 with a compiled graph in a driver device buffer, then type 4.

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
- **Types** (U561): 1 = crashes on a null pointer; 2 = CopyData (status 12);
  3 = **register graph** (`Graph memory cannot be reached by firmware`, status
  3); 4 = needs a registration handle (`Invalid registration handle
  0x100000004`, status 3); 5 = setup; 6 = returns 0; 7 = trips a refcount
  CHECK and resets the A32.
- **Memory windows**: the firmware's device-buffer window is `0x101xxxxx`
  (MPU region 08), where the stock HAL puts graph memory; server-side
  `MAP_BUFFER` iovas land in `[0x11040000, 0xFFFFFFC0]` (region 10).
- **Responses**: 24 bytes per slot; word 0 is the seq, word 2 is the status.
  **Zero the slot before the doorbell and wait 5 ms after the seq matches**:
  the queue is not zeroed between boots and a stale slot can echo the new seq
  (U559).
- **Firmware MPU windows** (from the type-1 abort backtrace): code
  `[0x0FF00000, 0x0FF06D40]`, host buffers `[0x11040000, 0xFFFFFFC0]`,
  `[0x10100000, 0x103FFFC0]`, `[0x11000000, 0x1103FFC0]`; build
  `pro_tpu_20260603.0.0`, CL 925724637.

## 4. Next steps, in order

1. **Register the graph (type 3).** `out/tpu/ssd-exec.bin` is a DWN executable
   from `ssd_edgetpu.tflite` (6,877,268 B). Field 2 is the graph descriptor:
   the handler parses it with `0x100b21c4`, which is **not** a raw
   `{base,size}` (U562: a raw pair at `0x60` data-aborted the firmware). Its
   call site at `0x100b2652` takes a u32 from the target and passes
   `target+4`, so read that call site and the vendor RegisterGraph builder
   first. The memory must satisfy `base >= 0x11000000` and
   `base+size < 2^32` and be in the firmware's memory manager; `0x101xxxxx`
   (a driver device buffer, MPU region 08) is where the stock HAL puts it.
2. **Invoke (type 4)** with the registration handle type 3 returns (the
   invalid-handle message names the format, `0x1_0000_000N`); then type 6
   (status 0) to deregister.
3. **A smaller graph** if wanted: the chroot holds `mini-fc-u8.tflite`,
   `libedgetpu_tflite_compiler.so` and the vendor runtime.
4. **Invoke and compare** against a CPU reference, then the vendor HAL
   (`tools/edgetpu-run.c`) and the `omamobile-tpu` service.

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
