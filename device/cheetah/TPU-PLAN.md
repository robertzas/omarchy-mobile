<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-16, rev 106): **the setup command now reaches its handler, and
the handler accepts the payload's global scratch buffer. The publisher behind
it still answers FAILED_PRECONDITION (9) with no log line, so the setup does
not complete, every later command is refused, and no model has run. No
inference is claimed.**

Rev 106 re-evaluates the program after a session that produced six new
measured facts (§1 rows 13-19). It corrects a systematic address error in
every earlier revision, identifies the gate's dispatch target in the real
CP3A image (vtable slot +0x68 = the setup handler `0x100b2a20`), decodes the
payload layout the handler actually reads (base u64 at 56, size u64 at 64),
and records the first firmware log line ever produced by a setup command from
Linux: `buffer.h:28 - Cannot create a valid buffer with address … and size …`.
The plan is restated end to end (§3) and condensed: the rev 98-105 narrative
lives in [TPU-HISTORY.md](TPU-HISTORY.md).

## 0. The one blocker

The VII element (48 B: `seq`, `code`, `flags`, input `{addr,size,flags}`,
output `{addr,size,flags}`) carries a FlatBuffer. The gate parses the input
buffer at the element's address, reads field 1, and on **5** calls
`ctx->vtable[0x68](ctx, field2 target)`. That slot is the setup handler
`0x100b2a20`.

The handler reads the scratch list out of the payload's **field 2 target**:
count at 52, then a 16-byte entry at 56 = `{u64 base, u64 size}`. It builds a
`Buffer(base, size)` and hands it to the publisher `0x100b2704`, which
allocates the app-context scratch (0xaf0 bytes) and registers the global
scratch. On success the handler sets `[this+0x94]+0x14 = 1` (setup done) and a
second setup command would log `Setup is already done, yet received another
setup command.`

Measured today with the stock 128-byte command:

| base / size in the payload | firmware log | status |
| --- | --- | --- |
| `0x10000000000000` / 0 (patched into the wrong words) | `ERR buffer.h:28 - Cannot create a valid buffer with address 0x10000000000000 and size 0` | 9 |
| `0xfff00000` / `0x100000` (stock, not mapped on this phone) | none | 9 |
| `0xffe00000` / `0x100000` (mapped at exactly that iova) | none | 9 |

So the Buffer is accepted when the address is a mapped iova, and the
publisher fails **after** it, silently. That is the one blocker: find the
publisher's silent 9. §3 S1b lists the ways, in order of information per boot.

## 1. Load-bearing facts

| # | Fact | Evidence |
| --- | --- | --- |
| 1 | **Runtime VA = file offset + 0x0FFFF000.** The 4 KiB TPUF header is not mapped. Older revisions' addresses (e.g. "gate 0x10004360") are file-derived and 0x1000 too high as runtime addresses: the gate is `0x10003360`. | U529 |
| 2 | The gate `0x10003360` validates `in.addr` (0x100031a8), reads field 1 (u8 at vtable+6), and on 5 calls `[ctx->vtable+0x68](ctx, field2 target)` | CP3A disassembly |
| 3 | `ctx`'s vtable is at `0x100e41a4` (two null words, then Thumb pointers); `+0x68 = 0x100b2a21` (setup handler), `+0x58 = 0x100b1ae1` | image + xref |
| 4 | The setup byte is `[ctx+0x94]+0x14`; clear = not set up (only type 5 is dispatched), set = commands 1..7 go through a jump table | gate 0x100033ac |
| 5 | The setup handler `0x100b2a20` reads the payload's field 2 target as a table: count at 52, `{u64 base @56, u64 size @64}` | disassembly + U533/U534 |
| 6 | The publisher `0x100b2704` builds a Buffer first (`buffer.h:28` logs an invalid address/size), then allocates 0xaf0 bytes via the app-context vtable and registers the global scratch | disassembly + U533 |
| 7 | An invalid Buffer address/size returns 9 **with** a log; a valid one returns 9 **without** a log (the publisher's later failure) | U533, U534 |
| 8 | The publisher requires the scratch base in `[0x11000000, 0xFFFFFFFF)` | publisher 0x100b275e |
| 9 | A 1 MiB host mapping after a 4 KiB dummy lands at **0xffe00000** (the top page is reserved, so `0xfff00000` cannot hold 1 MiB) | U532, U534 |
| 10 | `hal-sync.bin` (128 B, stock HAL) is a valid command: field 1 = 5, field 2 target at 44, count 1, base `0xfff00000`, size `0x100000` | U526, U534 |
| 11 | The element's code is `u32` at +8 and is **not** the gate's type; the gate's `%d` is field 1 of the buffer it parsed | U475, U502 |
| 12 | A low DRAM page (`kci_lowmem`) is read at its physical address; an IOMMU iova is not | U518 |
| 13 | The response is 24 B; status = `word2 & 0xffff`; `word3` (retval) = `0x100165cd`, a **code address**, not padding | U535 |
| 14 | The KCI setup code 6 times out (KCI has no setup) | U522 |
| 15 | The two pre-relocation pointer families: literal-pool words already hold runtime VAs, while some table slots hold `0x0FF0xxxx` values that are `runtime − 0x100000` (e.g. `0x0ff03205`). Do not consume them raw. | U529 |
| 16 | `fixup` (`sel`): the phone loads CP3A `7ea9100f…` (925724637); `out/tpu/*.fw` is the A17 image `52c1ccc…` (539775951). Always hash first. | U524 |
| 17 | One opener powers the island; a probe power cycle at module load does not spend it, but any failed client open does | U488, U531 |
| 18 | `tpu-exec.py` runs the client as uid 1000; `/dev/janeiro` must be 0666 | every run |
| 19 | The modem must be stopped before a reboot; the unit (`omamobile-tpu`) must be masked for an experiment | AGENTS.md, every run |

## 2. How the stack fits

Host page at a firmware-readable **physical** address (`kci_lowmem`, a
`ZONE_DMA32` page) → 48-byte VII element in the group's command queue →
firmware parses the input FlatBuffer → gate → `vtable[0x68]` (setup handler) →
field 2 target's scratch entry → publisher → response ring; the driver wakes
the group and userspace reads 24-byte responses.

The firmware's address space is not the host's: the carveout is
`0x93000000 -> virt 0x10000000` (16 MiB), `ns[0]` is `0x12000000` for 18 MiB,
and it reads low DRAM identity. Its own code is at `file + 0x0FFFF000`.

## 3. The program

`S0` is done: power-up, firmware load, KCI, group, mapping, submit/response,
chroot, low-page delivery. Each later stage names its pass signal; nothing
advances on a log that is not new bytes.

**S1 - the setup is accepted** (current). The handler and the Buffer are
proven; the publisher's silent 9 is what remains.

- **S1a (done): the payload schema.** Field 2's target, count at 52, base at
  56, size at 64. `tools/tpu-setup-payload.py --show` decodes it; do not write
  the root's field 0 (the old tool did, and it is not read).
- **S1b (next, one boot per variant): the publisher's failure.** In order:
  1. submit the same payload with `size` 0x2000, 0x10000, 0x100000 and with
     `base` at the low-phys page's *iova* (map it, use the iova the driver
     prints) - a size or alignment threshold shows as a new log;
  2. submit it **twice** in one power-up (`TSWEEP_SEQ=5,5`): if the first
     completes, the second logs `Setup is already done…`; if neither logs,
     the publisher fails before its own messages (a new probe is needed);
  3. read `0x100b2704` forward from 0x100b2720 and name every call that can
     return 9 without logging (`0x100b2b08`, `0x100b2b20`, `0x100b2ba0`, and
     the 0xaf0-byte allocation through `[[this+0x94]+0x10]`); the first one
     that takes our new Buffer is the target.
- **S1c (one boot): the A17 image.** The phone loads CP3A; the A17 image's
  handler may accept its own HAL's command. Copy `out/tpu/edgetpu-janeiro.fw`
  to `/lib/firmware/updates/google/edgetpu-janeiro.fw`, reboot, run, revert.
  Name the image by sha256 in every result.
- **S1d (owner-gated, last): the stock oracle.** Capture the real exchange on
  stock Android ([TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md)); slot A is the
  way back and a fresh NV backup follows that boot.

**S2 - the scratch is published.** Pass: a second setup logs `Setup is already
done…`, or any other command no longer logs the gate line. Record the code.

**S3 - an executable loads.** The model (or a register graph) goes into a
device buffer; the element carries the HAL's command code (its switch uses
4/6/8/10/20/22/24/26/28) with the graph in the buffer. Use `mini-fc.tflite`
and the `mini-fc-*` artifacts, and the driver's `vii-payload` dump to prove
the graph bytes are at a readable address.

**S4 - invoke and compare.** Submit the invoke element with input and output
buffers; compare against `mini-fc-cpu.bin`. Pass: byte-identical, then
`omamobile-tpu --selftest` 0.

**S5 - HAL integration.** Run the vendor HAL against a transport that puts
every firmware-parsed buffer at a physical low address, or keep our client.
The HAL is only useful if its own setup works; do not gate S6 on it.

**S6 - service and benchmark.** `omamobile-tpu` starts the stack, runs the
self-test at boot, exposes a benchmark; the final gate is a model inference
from a normal Omarchy process as the session user (not root).

## 4. Runbooks

### R0 - read-only baseline

```sh
tools/phone-ssh --fresh 'uname -r; cat /sys/class/power_supply/*/capacity | head -1;
  systemctl is-active omamobile-tpu omamobile-modem;
  cat /sys/kernel/debug/edgetpu/janeiro/image_config'
```

Stop under 15 % battery.

### R1 - one-power-up boot

```sh
tools/phone-ssh 'systemctl mask omamobile-tpu; systemctl stop omamobile-modem; sync; systemctl reboot'
# wait for a fresh SSH with uptime < 120 s, then:
tools/phone-ssh 'modprobe janeiro; while [ ! -e /dev/janeiro ]; do sleep 0.5; done; chmod 666 /dev/janeiro'
```

The first `/dev/janeiro` opener owns the boot's only power-up. A failed open
spends it too. Unmask and start the unit after the run.

### R2 - deliver a payload and submit it

```sh
CH=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "for d in dev proc sys; do mountpoint -q \$CH/\$d || mount --bind /\$d \$CH/\$d; done;
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro \$CH/dev/edgetpu"
tools/phone-ssh 'cat > '$CH'/vendor/etc/setup.bin' < out/tpu/setup.bin
tools/phone-ssh 'D=/sys/kernel/debug/edgetpu/janeiro;
  cat '$CH'/vendor/etc/setup.bin > $D/kci_payload;
  echo 4096 > $D/kci_lowmem; dmesg | grep kci_lowmem | tail -1'
# take the physical address from that line, then
tools/phone-ssh "R=$CH TSWEEP_CODE=5 TSWEEP_ADDR=<phys> TSWEEP_SIZE=4096 \
  TSWEEP_SCRATCH=0x100000 TSWEEP_SCADDR=<the iova the tool prints> \
  timeout 120 /root/tpu-exec.py run /vendor/bin/tpu-typesweep /vendor/etc/setup.bin 27 5 5"
```

`TSWEEP_SCRATCH` and `TSWEEP_SCADDR` are **hex** (the tool uses `envhex`);
`TSWEEP_SIZE` and `TSWEEP_DUMMY` are decimal. A 1 MiB scratch after the 4 KiB
dummy is `0xffe00000`; patch the payload's base to that value. Pass/fail comes
from **new** dmesg lines and `rsp`'s word 2 low 16 bits.

### R3 - payloads

```sh
tools/tpu-setup-payload.py --show out/tpu/setup-ffe-v3.bin
tools/tpu-setup-payload.py -o out/tpu/setup-x.bin --base 0xffe00000 --size 0x100000
```

### R4 - firmware analysis of the right image

```sh
tools/phone-ssh --fresh 'cat /lib/firmware/updates/google/edgetpu-janeiro.fw' > logs/tpu/fw/cp3a-7ea9100f.fw
sha256sum logs/tpu/fw/cp3a-7ea9100f.fw   # must be 7ea9100f…
tools/tpu-xref.py 0x100EEEFC              # every site naming an address
tools/tpu-dis.py 0x10003360               # annotated Thumb-2 dump
```

## 5. Decisions and do-not-repeat

- **Address convention.** Runtime VA = file offset + 0x0FFFF000. Every older
  address in this plan family is 0x1000 too high; subtract 0x1000. A string
  read at the wrong offset wasted a rev (U529).
- **Do not trust a pre-relocation table slot.** `0x0FF0xxxx` values are
  `runtime − 0x100000`; `0x100xxxxx` values are already runtime.
- **Do not write the payload's root field 0** for the scratch list; the CP3A
  handler reads field 2's target (count 52, base 56, size 64).
- **Do not read `retval` (`0x100165cd`) as data**; it is a code address.
- **Do not mix hex and decimal knobs**: `TSWEEP_SCRATCH`/`TSWEEP_SCADDR` are
  hex, sizes are decimal. Passing `1048576` mapped 17 MB (U532).
- **Do not expect the stock base 0xfff00000 to be mappable**: the allocator
  reserves the top page; 1 MiB fits at 0xffe00000 (U534).
- **Do not point the element at an IOMMU iova** and expect the firmware to
  read it; use a `ZONE_DMA32` page (`kci_lowmem`).
- **Do not read the ring's stale entries**; only new dmesg bytes count.
- **Do not compare a whole response word to a code**: use `word2 & 0xffff`.
- **Do not try KCI code 6 again**; it times out (U522).
- **Do not put run scripts in `/tmp`** (tmpfs, cleared by the reboot).
- **Do not open the device while `omamobile-tpu.service` is active**; mask it
  first, and remember one power-up per boot.
- **Do not claim a model or an inference until one runs.**
- **Stop the modem before every reboot, announce screen effects, keep resets
  few (slot B is marked).**

## 6. References

- [TPU-STATUS.md](TPU-STATUS.md), [TPU-HISTORY.md](TPU-HISTORY.md) (U-log).
- [TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md).
- `prompt.md`: the handoff.
- Tools: `tools/tpu-typesweep.c`, `tools/tpu-setup-payload.py`,
  `tools/tpu-exec.py`, `tools/tpu-xref.py`, `tools/tpu-dis.py`,
  `tools/edgetpu-run.c`, `tools/tpu-capi-probe.c`, `tools/tpu-dba-client.c`,
  `tools/tpu-fwsetup.sh`.
- `logs/tpu/`: `fw/cp3a-7ea9100f.fw`, `s1e-run4..6-20261116.log`, every run.
- `~/omamobile-kernel/wt-tpu-stable` (driver), `~/omamobile-kernel/edgetpu-janeiro`
  (vendor reference), `out/stock-a17/` and `/var/lib/omamobile-tpu/chroot`
  (private).
