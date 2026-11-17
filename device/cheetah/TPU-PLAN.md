<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-16, rev 108): **the setup completed once and does not
reproduce.** At 18:15 a type-5 setup with the 16 MiB scratch at `0xfe000000`
returned status **0** (rev 107). Since 18:33 the same layout, payload and
firmware return status **9** with `Setup is not done yet received a command of
type 0`, while the driver's dump shows the correct payload bytes in the mapped
page. The blob, the mapping layout and order, the sync, the write timing and
the module build are ruled out (U547). The remaining suspect is the
**device-side translation**: which domain/page table the host mapping is
programmed into, and which context the firmware's mailbox reads through.

**No model has run and no inference is claimed.** The next stage is not S3: it
is instrumenting `edgetpu_mmu_map` (context, domain, mirror) and the live
`mappings` debugfs, then restoring a setup. Only then S3/S4.

## 0. What was blocking, and what it was

The gate `0x10003360` parses the element's input buffer as a FlatBuffer, reads
field 1, and on **5** calls `ctx->vtable[0x68]` = the setup handler
`0x100b2a20`. The handler reads the global-scratch list (count at 52,
`{u64 base @56, u64 size @64}`) and calls the publisher `0x100b2704`, which:

1. builds a `Buffer(base, size)` — an invalid one logs `buffer.h:28` and
   returns 9;
2. allocates `[ctx+0xdc]` bytes from that scratch through the pre-allocated
   allocator;
3. registers the region with the memory manager and allocates the 0xaf0-byte
   app context;
4. on success sets `[ctx+0x94]+0x14 = 1`.

**A 1 MiB scratch (the stock A17 value, and the largest this phone could map
with the old payload) never covers step 2, and that failure is the silent 9.**
A 16 MiB scratch at `0xfe000000` does, and the whole setup returns 0. The
three boots spent on "the publisher's silent 9" were spent on a size, not a
schema.

## 1. Load-bearing facts

| # | Fact | Evidence |
| --- | --- | --- |
| 1 | **Runtime VA = file offset + 0x0FFFF000.** Older revisions' addresses are file-derived and 0x1000 too high: the gate is `0x10003360`. | U529 |
| 2 | The gate `0x10003360` validates `in.addr`, reads field 1, and on 5 calls `ctx->vtable[0x68](ctx, field2 target)` | disassembly |
| 3 | `ctx`'s vtable is `0x100e41a4`; `+0x68 = 0x100b2a21` (setup handler); `+0x58` is called first | image + xref |
| 4 | The setup byte is `[ctx+0x94]+0x14`; clear = only type 5 is dispatched, set = types 1..7 go through a jump table, and a type-5 setup logs `vii_handler_layer.cc:483` and returns 9 | gate + handler |
| 5 | The handler reads the payload's field-2 target: count at 52, `{u64 base @56, u64 size @64}` | U533/U534 |
| 6 | The publisher's first failure is the app-context allocation from the scratch; **1 MiB is too small** | U538 |
| 7 | **16 MiB works**: base `0xfe000000`, size `0x1000000` → setup status 0 | U538 |
| 8 | The publisher needs the base in `[0x11000000, 0xFFFFFFFF)` and rejects `base+size` wrapping 32 bits (so `0xfff00000`+`0x100000` can never be valid) | publisher, U532 |
| 9 | The driver allocates iovas downward from the top and reserves the top page: with a 4 KiB dummy at `0xfffff000`, 1 MiB lands at `0xffe00000` and 16 MiB at `0xfe000000` | U532/U538 |
| 10 | **The response belongs to the submitted slot.** `g_idx` increments inside `submit_elem`, so printing after it read the next slot; every `rsp` before 2026-11-16 17:10 is void as evidence about that submission. Compare word 0 (the echoed seq) with the seq sent. | U537 |
| 11 | **Every element needs a fresh seq** (`seq = g_idx + 1` at submit time): a repeat of seq 1 while the tracker expects 2 logs `vii_tracker.h:465` and returns 9 | U536 |
| 12 | The status is `word2 & 0xffff`; `retval` (`0x100165cd`) is the response builder's code address | U535 |
| 13 | The element's code is the u32 at +8 and is **not** the gate's type; the gate's `%d` is field 1 of the buffer it parsed | U475/U502 |
| 14 | A low `ZONE_DMA32` page (`kci_lowmem`) is read at its physical address; an IOMMU iova is not, and userspace pages land above the window | U518/U536 |
| 15 | One opener powers the island; a failed open spends it; the module's probe power cycle does not | U488/U531 |
| 16 | `kci_lowmem` frees the previous page on each write, so one payload per boot | driver, U536 |
| 17 | The A17 image answers **3** where CP3A answers 9 for the same element; its scratch strings are identical, so CP3A is the target | U539 |
| 18 | The phone loads CP3A `7ea9100f…` (925724637); `out/tpu/*.fw` are A17 builds (`52c1ccc…`). Hash first. | U524 |

## 2. How the stack fits

Host payload page at a **physical** low address (`kci_lowmem`, `ZONE_DMA32`) →
48-byte VII element in the group's command queue → firmware parses the input
FlatBuffer → gate → `vtable[0x68]` (setup handler) → field-2 scratch entry →
publisher → global scratch → the firmware's setup state → 24-byte response in
the same slot. The firmware reads low DRAM identity; the carveout is
`0x93000000 -> virt 0x10000000` (16 MiB), and its code is at
`file + 0x0FFFF000`.

## 3. The program

`S0` power-up, firmware load, KCI, group, mapping, submit/response, chroot,
low-page delivery. `S1` and `S2` are done (2026-11-16).

**S1 - the setup is accepted. DONE.** Pass: the element returns status 0 and a
second setup logs `Setup is already done…`. Both measured (U538).

**S2 - the global scratch is published. DONE** by the same command: the
publisher registered the 16 MiB region and allocated the app context before it
set the flag.

**S3 - an executable loads** (next). The firmware now accepts types 1..7.
Sub-steps:
- **S3a: which type loads an executable.** The HAL's switch uses 4/6/8/10/20/
  22/24/26/28 for its commands; the gate's jump table covers 1..7. Build a
  payload whose field 1 is each of 1..7 in turn (one boot each) and watch the
  ring for a *new* line: a handler that parses field 2/3 will log on a
  malformed payload, which names it. Do not guess a type and call it loaded.
- **S3b: the graph.** `mini-fc.tflite` compiled to the firmware's format for
  the device, placed in the global scratch (16 MiB, base `0xfe000000`) at an
  offset the firmware can address, with the type's payload naming it.
- **S3c: the model's buffers** come from the same scratch; the driver's
  `viiq`/`cmdq` debugfs files and the ring are the read-back.

**S4 - invoke and compare.** Submit the invoke command with input and output
buffers in the scratch; compare against `mini-fc-cpu.bin`. Pass:
byte-identical, then `omamobile-tpu --selftest` 0.

**S5 - HAL integration.** Only if the vendor HAL's own setup works over a
transport that keeps every firmware-parsed buffer at a low physical address.

**S6 - service and benchmark.** `omamobile-tpu` runs the setup at boot, a
self-test, and a benchmark; the final gate is a model inference from a normal
Omarchy process as the session user.

## 4. Runbooks

### R0 - read-only baseline

```sh
tools/phone-ssh --fresh 'uname -r; cat /sys/class/power_supply/*/capacity | head -1;
  systemctl is-active omamobile-tpu omamobile-modem'
```

Stop under 15 % battery.

### R1 - one-power-up boot

```sh
tools/phone-ssh 'systemctl mask omamobile-tpu; systemctl stop omamobile-modem; sync; systemctl reboot'
# wait for a fresh SSH with uptime < 120 s (sshd can lag: retry `true` until it answers)
tools/phone-ssh 'modprobe janeiro; while [ ! -e /dev/janeiro ]; do sleep 0.3; done; chmod 666 /dev/janeiro'
CH=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "for d in dev proc sys; do mountpoint -q \$CH/\$d || mount --bind /\$d \$CH/\$d; done;
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro \$CH/dev/edgetpu"
```

A failed open spends the boot's power-up. Unmask and start the unit after the
run (`systemctl unmask omamobile-tpu`), or leave it masked for the next boot.

### R2 - the setup that works (the reference run)

```sh
tools/tpu-setup-payload.py -o out/tpu/setup-fe-16m.bin --base 0xfe000000 --size 0x1000000
tools/phone-ssh "cat > $CH/vendor/etc/setup.bin" < out/tpu/setup-fe-16m.bin
D=/sys/kernel/debug/edgetpu/janeiro
tools/phone-ssh "cat $CH/vendor/etc/setup.bin > $D/kci_payload; echo 4096 > $D/kci_lowmem;
  dmesg | grep kci_lowmem | tail -1"
# take the physical address, then: 16 MiB scratch, dummy first, base patched to 0xfe000000
tools/phone-ssh "cd /root; R=$CH TSWEEP_CODE=5 TSWEEP_ADDR=<phys> TSWEEP_SIZE=4096 \
  TSWEEP_SCRATCH=0x1000000 TSWEEP_SCADDR=0xfe000000 TSWEEP_REPEAT=2 \
  timeout 150 /root/tpu-exec.py run /vendor/bin/tpu-typesweep /vendor/etc/setup.bin 27 5 5"
```

Expect `rsp 0x1 0x0 0xf000000 …` (status 0), then `rsp 0x2 0x0 0xf000009 …`,
then in dmesg/ring `Setup is already done, yet received another setup
command.` `TSWEEP_SCRATCH`/`TSWEEP_SCADDR` are **hex**; sizes are decimal.

### R3 - payloads

```sh
tools/tpu-setup-payload.py --show out/tpu/setup-fe-16m.bin
tools/tpu-setup-payload.py -o out/tpu/x.bin --base 0xfe000000 --size 0x1000000
```

### R4 - firmware analysis of the right image

```sh
sha256sum logs/tpu/fw/cp3a-7ea9100f.fw   # must be 7ea9100f…
tools/tpu-xref.py 0x100EEEFC
tools/tpu-dis.py 0x10003360
```

## 5. Decisions and do-not-repeat

- **Runtime VA = file offset + 0x0FFFF000**; subtract 0x1000 from any address
  written before rev 106.
- **Do not trust a pre-relocation table slot** (`0x0FF0xxxx` = runtime −
  0x100000).
- **Do not write the payload's root field 0**; the scratch list is field 2's
  target at 52/56/64.
- **A silent 9 from the publisher is a size, not a schema.** Try a bigger
  scratch before re-reading the parser.
- **16 MiB at 0xfe000000** is the reference scratch; 1 MiB fails silently. The
  minimum is not measured.
- **`0xfff00000` + `0x100000` can never be valid**: `base+size` wraps 32 bits.
  The stock A17 value is not usable here.
- **Stamp `seq` at submit time**; a repeat of an old element is refused
  (`vii_tracker.h:465`).
- **Read the response from the submitted slot**, and check word 0 equals the
  seq sent; otherwise a stale slot reads as a plausible status (U537).
- **Do not read an iova as the element's address**; only `ZONE_DMA32` pages
  (`kci_lowmem`) are in the firmware's window. One payload per boot.
- **Do not read `retval` as data**; it is a code address.
- **One power-up per boot.** A second open after a failed run is refused
  (`K1: power-up 2 refused`, `EBUSY`); a failing client spends the boot, so
  one experiment per reboot (U546).
- **The payload dump is exact-match.** `vii-payload …: no mapping` for an
  address inside a larger mapping is expected, and a client that exits clears
  the group before the dump runs (U545). Hold the fd open when a dump matters.
- **Do not re-burn boots on client layouts.** The setup failure since 18:33 is
  not the blob, the page address, the mapping order, the sync, the write
  timing or the module (U547). Instrument the driver instead.
- **A failed read and a zero page look different:** outside the scratch the
  firmware reads `0`, inside it `0xff` (U548). Use that to tell an unmapped
  address from a mapped page that is not ours.
- **Do not claim a model or an inference until one runs.**
- **Stop the modem before every reboot, announce screen effects, keep resets
  few (slot B is marked).** The A17 swap is reversible: keep `$F.cp3a` and
  restore it (sha256 `7ea9100f…`).

## 6. References

- [TPU-STATUS.md](TPU-STATUS.md), [TPU-HISTORY.md](TPU-HISTORY.md) (U-log).
- [TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md).
- `prompt.md`: the handoff.
- Tools: `tools/tpu-typesweep.c`, `tools/tpu-setup-payload.py`,
  `tools/tpu-exec.py`, `tools/tpu-xref.py`, `tools/tpu-dis.py`,
  `tools/edgetpu-run.c`, `tools/tpu-capi-probe.c`, `tools/tpu-dba-client.c`,
  `tools/tpu-fwsetup.sh`.
- `logs/tpu/`: `s1j`/`s1k`/`s1l-*20261116.log` (the setup accepted and
  confirmed), `s1i-a17-*` (the A17 image), `fw/cp3a-7ea9100f.fw`.
- `~/omamobile-kernel/wt-tpu-stable` (driver), `out/vendor-chroot-edgetpu`
  (bionic for the clients), `/var/lib/omamobile-tpu/chroot` (private).
