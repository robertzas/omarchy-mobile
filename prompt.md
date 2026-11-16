# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-16, rev 105.** Read `AGENTS.md`, then `device/cheetah/TPU-PLAN.md`
(the plan of record, rev 105). Live status: `device/cheetah/TPU-STATUS.md`
(newest first). Evidence: `device/cheetah/TPU-HISTORY.md` (the U-log;
U518-U527 are this session's).

**The goal is not met: no model has run and no inference is claimed.** The
transport, the firmware load, the driver, the VII channel and the chroot all
work. The firmware reads host memory at a low physical address and *dispatches*
the setup command; the setup handler answers FAILED_PRECONDITION (9) without a
log line, so the global scratch is never published and every later command is
refused.

## 1. The state in one screen

| Works | Evidence |
| --- | --- |
| Power-up, GSA firmware load (CP3A 925724637), KCI 11/2/5 | dmesg after the first opener |
| KCI OPEN_DEVICE/CLOSE_DEVICE/GET_USAGE (9/10/21) | dmesg |
| VII group create/finalize, buffer map, sync, element submit and response ring | `typesweep` runs |
| The firmware parses a buffer at a **physical** low address | 0xff page logs type 255 (U518) |
| The type-5 setup command is dispatched (no gate line) | U519 |
| The chroot, binds and `tpu-exec.py` run path | every run |

| Does not work | Evidence |
| --- | --- |
| The setup handler accepts the stock 128-byte command | code 9, no log, empty and 1-entry scratch vectors (U519, U521) |
| Any later command | gate line `Setup is not done yet received a command of type N` |
| KCI code 6 as a setup route | ETIMEDOUT, -110 (U522) |

The one fact that unlocked progress: the firmware reads **low DRAM identity**.
An IOMMU iova (`0xffexxxx`) is not physical memory, so the firmware parsed
zeros; a `ZONE_DMA32` page served by `kci_lowmem` is read correctly.

## 2. The device and the build

- Pixel 7 Pro, `cheetah`, gs201, slot B marked, kernel
  `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`.
- Firmware: `/lib/firmware/updates/google/edgetpu-janeiro.fw`, sha256
  `7ea9100f…`, 1,039,168 B, version 925724637 (CP3A). **`out/tpu/*.fw` is a
  different image (A17, `52c1ccc…`, 1,038,272 B, 539775951).** Never analyse
  a firmware file without hashing it first (U524).
- Kernel driver: `~/omamobile-kernel/wt-tpu-stable/drivers/edgetpu`, built as
  the `janeiro` module and installed on the phone.
- Chroot: `/var/lib/omamobile-tpu/chroot` (CP3A vendor files; private).
  Client tools: `/vendor/bin/tpu-typesweep`, `/root/tpu-exec.py`.
- The device node is `/dev/janeiro` with a **dynamic major** (501/502/505
  seen); `/dev/edgetpu` is a symlink to it.

## 3. The boot protocol (one power-up per boot)

The first `/dev/janeiro` opener powers the island; the last close powers it
down; a second open in the same boot times out (U381). So every experiment
gets its own boot, and `omamobile-tpu.service` must be masked so nothing else
opens the device first.

```sh
# 1. announce the reboot, stop the modem, mask the unit
tools/phone-ssh 'systemctl mask omamobile-tpu; systemctl stop omamobile-modem; sync; systemctl reboot'
# systemctl stop omamobile-modem takes ~40 s and ends "failed" by design
# 2. wait for a fresh SSH (about 25 s)
for i in $(seq 1 24); do tools/phone-ssh --fresh true 2>/dev/null && break; sleep 5; done
# 3. load the module, wait for the node, make it world-readable
tools/phone-ssh 'modprobe janeiro; while [ ! -e /dev/janeiro ]; do sleep 0.5; done; chmod 666 /dev/janeiro'
# 4. binds and the node alias, before the first opener
CH=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "for d in dev proc sys; do mountpoint -q \$CH/\$d || mount --bind /\$d \$CH/\$d; done;
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro \$CH/dev/edgetpu"
```

After the run, unmask and start the unit so the phone is back in its normal
state: `systemctl unmask omamobile-tpu; systemctl start omamobile-tpu`.

## 4. The experiment protocol

1. Build the payload on the laptop (`tools/tpu-setup-payload.py` for the
   setup command).
2. Copy it into the chroot:
   `tools/phone-ssh 'cat > /var/lib/omamobile-tpu/chroot/vendor/etc/exp.bin' < out/tpu/exp.bin`
3. Put it at a firmware-readable address:
   `cat $CH/vendor/etc/exp.bin > $D/kci_payload; echo 4096 > $D/kci_lowmem`
   and read the physical address from the new dmesg line
   (`kci_lowmem size 4096 phys 0x… payload N`).
4. Submit with the element pointing at that address:
   `R=$CH TSWEEP_ADDR=<phys> TSWEEP_SIZE=<len> TSWEEP_CODE=<code> timeout 220 /root/tpu-exec.py run /vendor/bin/tpu-typesweep /vendor/etc/exp.bin 27 5 5`
5. Read **new** dmesg lines and the `rsp` word 2 (low 16 bits = KCI status).
6. Record the result as a U-entry, in the status and in the plan's next step.

`kci_lowmem` copies `kci_payload` **at allocation time**: write the payload
first, then write the size. Writing a new size frees the previous page.

## 5. The gate, as code

The 48-byte element is `{u64 seq; u32 code; u32 flags; Buffer in; Buffer out}`
with `Buffer = {u64 addr; u32 size; u32 flags}`. The firmware parses
`in.addr` as a firmware address; the window check is coarse
(`0x11000000..0xFFFFFFFF`) and low DRAM is identity-read.

The gate at `0x10004360` (CP3A image):

```
parse(in.addr) -> buffer, status
field1 = *(u8 *)(root + vtable[1])
if field1 == 5:
    handler = ctx->vtable[0x68]
    return handler(ctx, field2 target)      # u16 status
else:
    log "Setup is not done yet received a command of type %d"
    return 9
```

`hal-sync.bin` (the stock HAL's 128-byte command) is root 20, vtable 10:
field 0 = a vector at 76 with length 0, field 1 = 5, field 2 = a table whose
field 0 is the u32 4. The `0xfff00000`/`0x100000` pair at 52 is stale bytes,
not reachable from any field (U526).

The handler's object is built at runtime: no literal or branch names the gate,
its caller (`0x100045b8`) or the vtable entry. Static resolution is closed
(U525); do not run another xref sweep.

## 6. Traps that cost boots

1. **`tpu-exec.py`'s `R` is the chroot path**, not a flag. `R=1` gives
   `FileNotFoundError` at `os.chroot`.
2. **`run` executes the client as uid 1000**, so `/dev/janeiro` must be 0666;
   otherwise the client dies with `typesweep: fd -1` before any traffic.
3. **`%pap` prints 16 hex digits plus more fields**; trim with
   `sed 's/.*phys \([^ ]*\).*/\1/'`.
4. **`kci_lowmem` copies the payload at allocation time** (see §4).
5. **`tpu-exec.py` drops env vars not on its whitelist**; `TSWEEP_*` is on it.
6. **`/tmp` is tmpfs and is wiped by the reboot**; run scripts live in
   `/root` (`/root/tpu-exec.py`).
7. **The device debugfs files are under `/sys/kernel/debug/edgetpu/janeiro/`**,
   not `/sys/kernel/debug/edgetpu/`.
8. **One power-up per boot**; a second opener times out. Mask the unit.
9. **`omamobile-tpu.service` must be masked** for an experiment; if it is
   active it owns the power-up.
10. **Name the firmware by sha256**: the phone's CP3A is `7ea9100f…`;
    `out/tpu/*.fw` is the A17 image. Analysing the wrong image wasted a pass
    (U524).
11. **An iova is not physical memory.** Point the element at a `kci_lowmem`
    page, never at `0xffexxxx`.
12. **The response status is `word2 & 0xffff`**, not the whole word
    (`0xf000009` = status 9).
13. **Only new dmesg bytes count**; the ring keeps old lines.
14. **`envhex` vs decimal `envu`:** `TSWEEP_ADDR` is hex; `TSWEEP_SIZE`,
    `TSWEEP_DEVSZ`, `TSWEEP_DUMMY`, `TSWEEP_FILL` and `TSWEEP_MAPFLAGS` are
    decimal. `TSWEEP_DEVSZ=0x100000` parses as 0 and the device-buffer
    allocation fails with `allocate_device_buffer -> -1 size 0`.
15. **Do not `mknod`, `rmmod` or `insmod`**; use the node the driver creates.
16. **Do not open the device twice in a boot** (U381).

## 7. The next actions

- **S1a is closed (negative):** `EDGETPU_ALLOCATE_DEVICE_BUFFER` returns -1
  even with `TSWEEP_DEVSZ=1048576` (decimal), and `TSWEEP_DUMMY=8` plus the
  type-5 setup still answers 9 with no handler line. The buffer count and the
  dmabuf path are not the blocker.
- **S1b (offline, then one boot):** rebuild field 2 and field 0's vector as
  the HAL's builder does (`libdarwinn_hal` `0x14de980`, `hal-builder.txt`);
  add the variants to `tools/tpu-setup-payload.py`.
- **S1c (one boot):** copy the A17 image into
  `/lib/firmware/updates/google/edgetpu-janeiro.fw`, reboot, run, revert.
  It must be hashed before and after; the phone's normal image is CP3A.
- **S1d (owner-gated, last):** the stock oracle
  ([TPU-STOCK-ORACLE.md](device/cheetah/TPU-STOCK-ORACLE.md)) to capture the
  exact setup exchange on stock Android. Slot A is the way back; a fresh NV
  backup follows that boot.

If S1 succeeds: verify with a second setup element (expect
`Setup is already done, yet received another setup command.`), then S3 (an
executable in a device buffer) and S4 (invoke against `mini-fc-cpu.bin`).

## 8. How to record results

- **TPU-HISTORY.md**: a `### U<n>: <title>` entry with the commands, the exact
  log lines (trimmed), the response word and what it proves or disproves.
  Numbers are sequential; do not reuse.
- **TPU-STATUS.md**: a dated section at the top, one bullet per finding.
- **TPU-PLAN.md**: bump the revision, update the status line and the next
  step; keep §1 to load-bearing facts only.
- **This file**: update §1 and §7.
- **Commit** with the temporary index so other people's staged files are left
  alone:

```sh
export GIT_INDEX_FILE=$(mktemp -u); git read-tree HEAD
git add -- device/cheetah/TPU-PLAN.md device/cheetah/TPU-STATUS.md \
  device/cheetah/TPU-HISTORY.md prompt.md tools/tpu-setup-payload.py
git commit -m "TPU: …"
unset GIT_INDEX_FILE
git reset -q -- <the same paths>
```

Check the diff for identifiers first (`[0-9a-f]{2}(:[0-9a-f]{2}){5}`, the
SSID, the serial); `logs/` is gitignored.

## 9. Evidence index

| File | What it proves |
| --- | --- |
| `logs/tpu/rf2-20261116.log` | hal-sync at a low page: no gate line, code 9 |
| `logs/tpu/rf3-20261116.log` | 0xff at a low page: type 255 (low DRAM is read) |
| `logs/tpu/rg2-20261116.log` | one 18 MiB scratch at `0x12000000`: still code 9 |
| `logs/tpu/rg3-20261116.log` | element code 11: no gate line, still code 9 |
| `logs/tpu/rh-20261116.log` | `kci_send 6` → -110 (ETIMEDOUT) |
| `logs/tpu/s1a-20261116.log` | `TSWEEP_DEVSZ=0x100000` parsed as 0 |
| `logs/tpu/fw/cp3a-7ea9100f.fw` | the image the phone actually loads |
| `logs/tpu/parse_fn_asm.txt`, `handler_asm.txt` | the element parser and the dispatcher |
| `logs/tpu/20261113-a9-hal-first.txt` | the stock HAL run (firmware 539775951) |

## 10. Safety and gates

- Reboots and slot-B `push` are covered; **stop the modem before every
  reboot** (a `push`/`reboot-to` skips its clean stop).
- Announce anything that changes the screen or the feel of the phone.
- Never write protected partitions, never touch `devinfo`, `persist`, `efs*`,
  `modem*`, and never run an unsuffixed `fastboot flash`.
- Keep resets few: slot B is marked, but a fallback costs tries.
- Do not claim a model or an inference until one runs.

## 11. Open questions

1. What does the setup handler validate before the scratch vector? (S1a/S1b)
2. Does the A17 image have a handler that accepts the A17 HAL's command?
   (S1c)
3. Which command code is the executable/register-graph load, and does it take
   the graph as `in` or as a named buffer? (S3; the HAL's switch uses
   4/6/8/10/20/22/24/26/28.)
4. Does the group need more than one mapped buffer before setup? (S1a variant)

## 12. Files and tools

- `tools/tpu-typesweep.c`: payload/element/address/flag knobs, sync, response
  print. Knobs: `TSWEEP_ADDR` (hex), `TSWEEP_SIZE`, `TSWEEP_CODE`,
  `TSWEEP_DEV`, `TSWEEP_DEVSZ`, `TSWEEP_DUMMY`, `TSWEEP_FILL`,
  `TSWEEP_MAPFLAGS`, `TSWEEP_W3`, `TSWEEP_W9`, `TSWEEP_ELEM`, `TSWEEP_CODES`.
- `tools/tpu-setup-payload.py`: decodes `hal-sync.bin` and rewrites the
  scratch vector (`--base`, `--size`, `--entries`, `--show`).
- `tools/tpu-exec.py`: chroot runner (`R`, `TPU_UID`, `TPU_GID`, `PRELOAD`,
  timeout).
- `tools/edgetpu-run.c`, `tools/tpu-capi-probe.c`, `tools/tpu-dba-client.c`,
  `tools/tpu-fwsetup.sh`: the model/runtime side, not yet past the gate.
- `out/tpu/`: the mini model, the CPU reference, the HAL disassembly excerpts.
- `~/omamobile-kernel/wt-tpu-stable`: the kernel source and build;
  `~/omamobile-kernel/edgetpu-janeiro`: the vendor driver reference.
