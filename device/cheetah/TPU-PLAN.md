<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-16, rev 109): **the setup is reproducible.** Two things were
wrong, and neither was the device-side translation: a VII payload is read at
its **physical** low-DRAM address (only `kci_lowmem`'s `ZONE_DMA32` page gives
userspace one), and the element's code must be **0** (code 5 is the CopyData
command, which CP3A refuses with status 12). With both, the type-5 setup
returns status 0, and the firmware dispatches later commands to their real
handlers: a field-1 type 1 given a setup-shaped payload read address 0 and
reset the A32 (U560). The 16 MiB scratch at `0xfe000000` stays an **iova**
mapped with `EDGETPU_MAP_BUFFER`; only the payload address is physical.

**No model has run and no inference is claimed.** S1 and S2 are done and
S3a (which type does what) is measured. The next stage is a valid type-1
payload (or types 3/4/6/7, one per boot), then the graph.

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
| 19 | **A VII payload is read at its physical address**: the setup on a `kci_lowmem` page (`0x83029000`) was parsed (type 5), while the same bytes at a mapped iova were read as zeros/garbage. `kci_lowmem` now reads back the page's phys. | U551-U554 |
| 20 | **The element's code is 0 for the setup and its commands.** Code 5 with the same payload returns 12 and logs `VII CopyData commands (DMA) are not supported on this platform`. | U555 |
| 21 | **The command type is the payload's field 1 at byte `0x1b`** (table at `0x14`, vtable at `0x0a`, field 1 at table+7). Patching `0x1c` (field 0's u32) leaves the payload a setup. | U557, U558 |
| 22 | **The response queue is stale across boots**: the driver does not zero it, and an old slot can echo the new seq, so `rq[0] == seq` passes on old data. Zero the 24-byte slot before the doorbell and wait 5 ms after the match. | U559 |
| 23 | **The setup commits**: with a physical payload and code 0, a later type-1 command is dispatched to a handler (which then read address 0 and reset the A32). | U560 |
| 24 | The firmware's MPU host-buffer window is **region 10, `[0x11040000, 0xFFFFFFC0]`**, which contains `0xfe000000`. Region 3 is code `[0x0FF00000, 0x0FF06D40]`; 8 is `[0x10100000, 0x103FFFC0]`. | U560 |
| 25 | **A firmware data abort resets the A32** (`Got a restart notification`); the group dies and every later submission times out. | U560 |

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

**S3a - the type map is measured. DONE (U560).** Field 1 is the type byte at
`0x1b`; 5 is the setup, 2 is **CopyData** (unsupported on CP3A, status 12), and
1 is a real handler that read address 0 and reset the A32 when given a
setup-shaped payload. Types 3, 4, 6 and 7 were not reached (the reset killed
the group). One type per boot now, and never a setup-shaped payload for a type
that parses a pointer.

**S3b - an executable loads** (next).
- Take the type-1 (or another) handler from the gate's jump table and
disassemble it to learn the FlatBuffer fields it reads, then send a matching
payload. The type-1 null read was a *data* abort at DFAR 0, PC `0x0FF02C98`
(the abort vector); the handler is in the gate's table.
- Or try types 3, 4, 6 and 7, one per boot, with a payload whose fields are all
zero, and read which one logs instead of crashing.
- **S3c: the graph.** `mini-fc-u8.tflite` compiled with the vendor's
`libedgetpu_tflite_compiler.so` (in the chroot) and placed in the scratch at
an offset the type's payload names; the model's buffers come from the same
scratch, read back with `viiq`/`cmdq` and the ring.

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
CH=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "mount --rbind /dev $CH/dev; mount --rbind /proc $CH/proc;
  mount --rbind /sys $CH/sys; ln -sfn janeiro /dev/edgetpu;
  ln -sfn janeiro $CH/dev/edgetpu"
tools/phone-ssh "cd /root; R=$CH TPU_UID=0 TPU_TIMEOUT=200 VII_PHYS=1 \
  VII_SETUP_CODE=0 VII_BLOB=0 VII_HOLD=10 timeout 220 /root/tpu-exec.py run \
  /vendor/bin/tpu-vii /vendor/etc/vii/setup-fe-16m.bin"
```

Expect `vii: setup provisioned at phys 0x…`, `rsp … status 0`, then `vii: setup
accepted (status 0)`. The setup has committed when a later command gets a
handler answer (a type-2 payload answers 12 and logs CopyData; a repeat setup
logs `Setup is already done`). `VII_PHYS=1` provisions every payload on the
driver's `kci_lowmem` page and submits it from that page's physical address;
the driver frees the previous page, so each payload is provisioned in turn and
the client waits for its response before overwriting it.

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
  seq sent; otherwise a stale slot reads as a plausible status (U537). **Zero
  the 24-byte slot before the doorbell and wait 5 ms after the seq matches**:
  the driver does not zero the queue between boots, and an old slot can echo
  the new seq (U559).
- **The element's code is 0**, for the setup and for a command: 5 is CopyData
  and CP3A answers 12 (U555). The *type* is the payload's field 1 at `0x1b`,
  never the element's code (U557).
- **The payload must be at a physical low-DRAM address**; only `ZONE_DMA32`
  pages (`kci_lowmem`) are in the firmware's window. The **scratch stays an
  iova** (`0xfe000000`, `EDGETPU_MAP_BUFFER`) — the two are different (U551,
  U557).
- **A firmware data abort resets the A32** and the group dies for the boot;
  one protocol experiment per boot, never a setup-shaped payload for a type
  that parses a pointer (U560).
- **`tpu-exec.py` drops every `VII_*` variable not in its whitelist**, and the
  chroot needs `mount --rbind /sys` for the driver's debugfs files (U552).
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
