# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-16, rev 106.** Read `AGENTS.md`, then `device/cheetah/TPU-PLAN.md`
(plan of record, rev 106). Live status: `device/cheetah/TPU-STATUS.md`
(newest first). Evidence: `device/cheetah/TPU-HISTORY.md` (the U-log;
U529-U535 are this session's).

**The goal is not met: no model has run and no inference is claimed.** The
transport, firmware load, driver, VII channel and chroot work. The setup
command now reaches its handler, the handler parses our payload, and it
accepts the global scratch `Buffer`. The publisher behind it
(`0x100b2704`) still answers FAILED_PRECONDITION (9) **without a log line**,
so the setup never completes, every later command is refused, and nothing
runs.

## 1. The state in one screen

| Works | Evidence |
| --- | --- |
| Power-up, GSA firmware load (CP3A 925724637), KCI 11/2/5 | dmesg after the first opener |
| KCI OPEN_DEVICE/CLOSE_DEVICE/GET_USAGE (9/10/21) | dmesg |
| VII group create/finalize, buffer map, sync, element submit, response ring | `typesweep` runs |
| The firmware parses a FlatBuffer at a **physical** low address | 0xff page logs `type 255` (U518) |
| The gate dispatches field 1 = 5 to the setup handler `0x100b2a20` | `buffer.h:28` line, U533 |
| The handler accepts a mapped scratch `Buffer` | no log, U534 |
| Two tools that resolve the image's addresses correctly (`tools/tpu-xref.py`, `tools/tpu-dis.py`) | U529 |

| Does not work | Evidence |
| --- | --- |
| The publisher accepts the scratch | status 9, no log (U534) |
| Any later command | gate line `Setup is not done yet received a command of type N` |
| KCI code 6 as a setup route | ETIMEDOUT, -110 (U522) |

## 2. The address convention (read this before any offline work)

The firmware file starts with a 4 KiB TPUF header that is **not mapped**. The
body is loaded at `0x10000000`, so

    runtime VA = file offset + 0x0FFFF000
    file offset = runtime VA - 0x0FFFF000

Check it: `0x100eeefc` is "Setup is not done yet…" (file `0xefefc`), and
`0x100eedcc` is "vii_handler_layer.cc" (file `0xefdcc`).

**Every address in rev ≤ 105 is a file offset plus 0x10000000, i.e. 0x1000
too high as a runtime address.** The gate is `0x10003360`, not 0x10004360;
the setup messages are at `0x100eeefc`/`0x100ef0fc`/`0x100ef138`/`0x100ef0ac`,
not 0x100f00fc etc. Subtract 0x1000 from any older address before using it.

Two pointer families appear in the image:
- literal-pool words already hold runtime VAs (e.g. `0x100eedcc`);
- some table slots hold **pre-relocation** values `0x0FF0xxxx`, which are
  `runtime − 0x100000` (e.g. `0x0ff03205` → `0x10003205`). Do not consume one
  raw as a code pointer.

Use `tools/tpu-xref.py ADDR…` (finds literal and movw/movt sites, resolves the
string) and `tools/tpu-dis.py ADDR` (annotated Thumb-2 dump). Do **not** run a
whole-image linear Capstone sweep: it desynchronises in the data.

## 3. The gate, the handler and the publisher, as measured

```
gate 0x10003360
  validate in.addr            (0x100031a8)
  field1 = *(u8*)(table + ldrh(vtable+6))
  if [ctx+0x94]+0x14 == 0 (not set up):
      if field1 == 5:  call [ctx->vtable+0x68](ctx, field2 target)
      else:            log "Setup is not done yet received a command of type %d"
                       return 9
  else (set up):
      switch field1 1..7 via the jump table; default: log "Invalid command.", return 3

ctx->vtable = 0x100e41a4   (two null words, then Thumb pointers)
  +0x58 = 0x100b1ae1       (called by the gate's caller before it)
  +0x68 = 0x100b2a21       (setup handler)

setup handler 0x100b2a20
  if [ctx+0x94]+0x14 != 0: log "Setup is already done…", return 9
  parse ctx(payload) field 2 target T:
      vtable size >= 6, field0 offset at vtable+4 -> uoffset -> entry list
      count = u32 at 52
      entry[0] = { u64 base @56, u64 size @64 }
  status = publisher(ctx, base, size)
  if status == 0: [ctx+0x94]+0x14 = 1     (setup done)
  return status

publisher 0x100b2704(ctx, base, size)
  Buffer(base, size)            <- buffer.h:28 logs an invalid address/size
  base must be in [0x11000000, 0xFFFFFFFF)
  allocate 0xaf0 bytes via [[ctx+0x94]->vtable+0x10 ... +0x1c]
  register the global scratch via [[ctx+0x94]->vtable+0x20]
  log sites: "Failed to allocate app context scratch memory of %lu bytes" (0x100b28f8),
             "Global scratch is too small…" (0x100b29bc),
             "No global scratches…" (0x100b2a9e),
             "Setup is already done…" (0x100b2ad8)
```

`hal-sync.bin` (128 B, the stock HAL's command) decodes as: root 20, vtable 10,
field 1 = 5, field 2 → a table at 44 whose field 0 is the scratch list; count 1
at 52, base `0xfff00000` at 56, size `0x100000` at 64. The root's field 0 (at
76) is **not** read; the old tool wrote there and learned nothing.

## 4. The device and the build

- Pixel 7 Pro, `cheetah`, gs201, slot B marked, kernel
  `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`.
- Firmware: `/lib/firmware/updates/google/edgetpu-janeiro.fw`, sha256
  `7ea9100f…`, 1,039,168 B, version 925724637 (CP3A). **`out/tpu/*.fw` is the
  A17 image (`52c1ccc…`, 1,038,272 B, 539775951).** Hash before analysing.
- Driver: `~/omamobile-kernel/wt-tpu-stable/drivers/edgetpu`, built as the
  `janeiro` module and installed on the phone.
- Chroot: `/var/lib/omamobile-tpu/chroot` (CP3A vendor files; private).
- Client: `/vendor/bin/tpu-typesweep` in the chroot, run through
  `/root/tpu-exec.py`; the device is `/dev/janeiro` (dynamic major),
  `/dev/edgetpu` is a symlink to it.
- One opener powers the island; the last close powers it down; a second open
  in the same boot is refused (`K1: power-up 2 refused`). A module probe's
  power cycle at boot does not spend it, but a client open that then fails
  does.

## 5. The boot protocol (one power-up per boot)

```sh
# 1. announce the reboot, mask the unit, stop the modem (takes ~40 s, ends "failed")
tools/phone-ssh 'systemctl mask omamobile-tpu; systemctl stop omamobile-modem; sync; systemctl reboot'
# 2. wait for a fresh SSH with uptime < 120 s
for i in $(seq 1 40); do up=$(tools/phone-ssh --fresh 'cut -d. -f1 /proc/uptime' 2>/dev/null || echo 999999);
  [ "$up" -lt 120 ] 2>/dev/null && break; sleep 5; done
# 3. module, node, permissions, chroot binds (before the first opener)
tools/phone-ssh 'modprobe janeiro; while [ ! -e /dev/janeiro ]; do sleep 0.3; done; chmod 666 /dev/janeiro'
CH=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "for d in dev proc sys; do mountpoint -q \$CH/\$d || mount --bind /\$d \$CH/\$d; done;
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro \$CH/dev/edgetpu"
# 4. after the run, put the phone back
tools/phone-ssh 'systemctl unmask omamobile-tpu; systemctl start omamobile-tpu'
```

Validate **every knob on the laptop** before step 3: an aborted run after
`open()` costs the boot (U531).

## 6. The experiment protocol

1. Build the payload on the laptop (`tools/tpu-setup-payload.py`).
2. Copy it in: `tools/phone-ssh 'cat > /var/lib/.../vendor/etc/exp.bin' < out/tpu/exp.bin`
3. Put it at a firmware-readable address:
   `cat $CH/vendor/etc/exp.bin > $D/kci_payload; echo 4096 > $D/kci_lowmem`
   (`kci_lowmem` copies `kci_payload` at allocation time, so write the payload
   first), then read the physical address from the new dmesg line.
4. Map the scratch **before** the payload is written if its base must match:
   the tool prints the iova it got, but the open already spent the power-up,
   so instead predict it (see below) and patch the payload's base at 56.
5. Submit:
   `R=$CH TSWEEP_CODE=5 TSWEEP_ADDR=<phys> TSWEEP_SIZE=4096 TSWEEP_SCRATCH=0x100000 TSWEEP_SCADDR=<iova> timeout 120 /root/tpu-exec.py run /vendor/bin/tpu-typesweep /vendor/etc/exp.bin 27 5 5`
6. Read **new** dmesg lines and `rsp` word 2 low 16 bits. Record a U-entry.

iova facts: a 1 MiB mapping after the 4 KiB dummy is `0xffe00000` (the top page
is reserved); a 17 MB one is `0xfe000000`. The stock `0xfff00000` cannot hold
1 MiB here.

## 7. Traps that cost boots (all measured)

1. **`tpu-exec.py`'s `R` is the chroot path**, not a flag.
2. **`run` executes the client as uid 1000**, so `/dev/janeiro` must be 0666.
3. **`TSWEEP_SCRATCH`/`TSWEEP_SCADDR` are hex** (`envhex`); `TSWEEP_SIZE`,
   `TSWEEP_DUMMY`, `TSWEEP_DEVSZ`, `TSWEEP_CODE`, `TSWEEP_FILL`,
   `TSWEEP_MAPFLAGS` are decimal. `TSWEEP_SCRATCH=1048576` mapped 17 MB.
4. **`kci_lowmem` copies at allocation time**; write `kci_payload` first.
5. **`tpu-exec.py` drops env vars not on its whitelist** (`TSWEEP_SCRATCH` and
   `TSWEEP_SCADDR` were added on 2026-11-16).
6. **`/tmp` is tmpfs**; run scripts live in `/root`.
7. **The debugfs files are under `/sys/kernel/debug/edgetpu/janeiro/`**.
8. **One power-up per boot**; mask the unit; a failed open spends it.
9. **Hash the firmware first**; CP3A is `7ea9100f…`.
10. **An iova is not physical memory** for the element; use `kci_lowmem`.
11. **Status is `word2 & 0xffff`**; `retval` (`0x100165cd`) is a code address.
12. **Only new dmesg bytes count**; the ring keeps old lines and its `used`
    counter is a 16-bit byte count.
13. **Do not `mknod`, `rmmod` or `insmod`**; use the driver's node.
14. **Addresses: runtime = file + 0x0FFFF000**; subtract 0x1000 from any rev
    ≤ 105 address.
15. **Do not write the payload's root field 0**; the scratch is in field 2's
    target (count 52, base 56, size 64).
16. **Do not expect `0xfff00000` to be mappable as 1 MiB.**

## 8. The next actions, in order

1. **S1b-1 (one boot per variant): the publisher's threshold.** Same payload,
   size 0x2000 / 0x10000 / 0x100000, base = the mapped iova. A new log line
   (`Failed to allocate…`, `Global scratch is too small…`) names the check.
2. **S1b-2 (one boot): submit the setup twice.** `tpu-typesweep` needs a
   `TSWEEP_SEQ` knob (add it: a comma-separated list of element codes, one
   submission each, same payload). If the first completes, the second logs
   `Setup is already done…`.
3. **S1b-3 (offline): read the publisher.** From `0x100b2720` forward, name
   every call that can return 9 without logging (`0x100b2b08`, `0x100b2b20`,
   `0x100b2ba0`, and the 0xaf0-byte allocation). The first one that takes our
   new Buffer is the target.
4. **S1c (one boot): the A17 image** — copy `out/tpu/edgetpu-janeiro.fw` to
   `/lib/firmware/updates/google/`, reboot, run, revert; hash before and after.
5. **S1d (owner-gated, last): the stock oracle**
   ([TPU-STOCK-ORACLE.md](device/cheetah/TPU-STOCK-ORACLE.md)).

If S1 succeeds: a second setup logs `Setup is already done…`; then S3 (an
executable in a device buffer) and S4 (invoke against `mini-fc-cpu.bin`).

## 9. How to record results

- **TPU-HISTORY.md**: a `### U<n>: <title>` entry with the commands, the
  exact log lines (trimmed), the response word and what it proves. Numbers are
  sequential; the next is U536.
- **TPU-STATUS.md**: a dated section at the top, one bullet per finding.
- **TPU-PLAN.md**: bump the revision, update the status line and the current
  sub-step; keep §1 to load-bearing facts only.
- **This file**: update §1, §8 and the next U number.
- **Commit** with the temporary index so other people's staged files are left
  alone:

```sh
export GIT_INDEX_FILE=$(mktemp -u); git read-tree HEAD
git add -- device/cheetah/TPU-PLAN.md device/cheetah/TPU-STATUS.md \
  device/cheetah/TPU-HISTORY.md prompt.md tools/tpu-setup-payload.py \
  tools/tpu-xref.py tools/tpu-dis.py tools/tpu-exec.py
git commit -m "TPU: …"
unset GIT_INDEX_FILE; git reset -q -- <the same paths>
```

Check the diff for identifiers (`[0-9a-f]{2}(:[0-9a-f]{2}){5}`, the SSID, the
serial) first; `logs/` is gitignored. AI agents never add `Signed-off-by:`.

## 10. Evidence index

| File | What it proves |
| --- | --- |
| `logs/tpu/s1e-run4-20261116.log` | base@52: `buffer.h:28 … address 0x10000000000000 and size 0`, code 9 |
| `logs/tpu/s1e-run5-20261116.log` | base@60: `address 0xffe00000fff00000 and size 0`, code 9 |
| `logs/tpu/s1e-run6-20261116.log` | base@56 = 0xffe00000, 1 MiB mapped: no log, code 9 (U534) |
| `logs/tpu/s1e-run3-20261116.log` | `TSWEEP_SCRATCH=0x100000` → `0xffe00000` (the allocator's top page) |
| `logs/tpu/rf3-20261116.log` | 0xff at a low page: `type 255` (low DRAM is read) |
| `logs/tpu/fw/cp3a-7ea9100f.fw` | the image the phone loads |
| `tools/tpu-xref.py` | string/constant xref map, correct base |

## 11. Safety and gates

- Reboots and slot-B `push` are covered; **stop the modem before every
  reboot**; announce the screen effects; keep resets few (slot B is marked).
- Never write protected partitions, never touch `devinfo`, `persist`, `efs*`,
  `modem*`, and never run an unsuffixed `fastboot flash`.
- Do not claim a model or an inference until one runs.

## 12. Open questions

1. What does the publisher check after the Buffer that returns 9 silently?
   (S1b)
2. Does the A17 image's handler accept the A17 HAL's command? (S1c)
3. Which command code loads an executable, and does it take the graph as `in`
   or as a named buffer? (S3; the HAL's switch uses 4/6/8/10/20/22/24/26/28)
4. Does the setup need the scratch mapped *and* a second submission (a batch
   with two elements) to complete? (S1b-2)

## 13. Files and tools

- `tools/tpu-typesweep.c`: payload/element/address/flag knobs, sync, response
  print. Knobs: `TSWEEP_ADDR` (hex), `TSWEEP_SIZE` (dec), `TSWEEP_CODE`
  (dec), `TSWEEP_DEV`, `TSWEEP_DEVSZ`, `TSWEEP_DUMMY`, `TSWEEP_FILL`,
  `TSWEEP_MAPFLAGS`, `TSWEEP_W3`, `TSWEEP_W9`, `TSWEEP_ELEM`, `TSWEEP_CODES`,
  `TSWEEP_SCRATCH` (hex), `TSWEEP_SCADDR` (hex).
- `tools/tpu-setup-payload.py`: decodes `hal-sync.bin` and rewrites count/base/
  size at 52/56/64 (`--base`, `--size`, `--entries`, `--show`).
- `tools/tpu-xref.py`: every literal or movw/movt site naming an address, with
  the string it points at; `--strings NEEDLE` lists string addresses.
- `tools/tpu-dis.py`: annotated Thumb-2 dump from a runtime address, with
  PC-relative literals resolved to strings.
- `tools/tpu-exec.py`: chroot runner (`R`, `TPU_UID`, `TPU_GID`, `PRELOAD`,
  timeout).
- `tools/edgetpu-run.c`, `tools/tpu-capi-probe.c`, `tools/tpu-dba-client.c`,
  `tools/tpu-fwsetup.sh`: the model/runtime side, not past the gate.
- `out/tpu/`: the mini model, the CPU reference, the payload variants.
- `~/omamobile-kernel/wt-tpu-stable`: the kernel source and build;
  `~/omamobile-kernel/edgetpu-janeiro`: the vendor reference.
