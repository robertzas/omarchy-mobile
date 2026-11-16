<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-16, rev 105): **the transport, firmware load, driver, VII
channel and chroot work. The firmware reads a host buffer at its physical
address and dispatches the setup command. The setup handler still answers
FAILED_PRECONDITION (9) without a log line, so nothing publishes the global
scratch, every later command is refused, and no model has run. No inference is
claimed.**

Rev 105 re-evaluates the plan: the rev 98-104 narrative is condensed into §1
and §5, and the program is restated end to end (§3). Three things are new: the
gate and its caller were read in the image the phone actually loads, KCI code 6
is closed as a route, and the firmware's `image_config` was read from the
driver (the non-secure region is `0x12000000`, 18 MiB).

## 0. The one blocker

The VII element (48 B: `seq`, `code`, `flags`, input `{addr,size}`, output
`{addr,size}`) carries a FlatBuffer. The gate at `0x10004360` parses the input
buffer at the address the element names and reads field 1. If field 1 is **5**,
it calls `ctx->vtable[0x68](ctx, field2 target)` and returns that handler's
16-bit status; any other value is refused with `Setup is not done yet received
a command of type %d`. The response word `0xf000009` is KCI status 9,
`FAILED_PRECONDITION`.

Measured, not inferred:

- **Low DRAM is read at its physical address.** A `ZONE_DMA32` page filled
  with 0xff (at `0x82f71000`) logs type 255, and `hal-sync.bin` at
  `0x82ebb000` logs **no gate line**: the command is dispatched (U518-U519).
- **The scratch vector is not the first failure.** The stock command with an
  empty vector and the same command with one 18 MiB entry at `0x12000000` (the
  firmware's own `ns[0]`, read from `image_config`) both answer 9 with no log
  (U519, U521).
- **KCI code 6 is not the setup.** The driver's enum skips it; the firmware
  never answers `kci_send 6` (ETIMEDOUT, -110). There is no KCI-side setup
  (U522).
- **The handler's object is built at runtime.** Neither the gate nor its
  caller (`0x100045b8`) is named by a literal or a branch in the image, so
  static vtable resolution is closed; do not run another xref sweep (rev 98,
  U525).

The blocker is a *contract* problem: what the setup handler expects of the
client/group state and of the command's contents. §3 S1 lists the four ways to
answer it, in order.

## 1. Load-bearing facts

| # | Fact | Evidence |
| --- | --- | --- |
| 1 | The gate at `0x10004360` parses `in.addr`, reads field 1, and on 5 calls `ctx->vtable[0x68](ctx, field2)` | `logs/tpu/fw/cp3a-7ea9100f.fw` |
| 2 | The gate's `%d` is field 1 of the payload (byte 27 in `hal-sync.bin`): 0 for zeros, 255 for an 0xff page, 5 for `hal-sync.bin` | gate lines under `logs/` |
| 3 | A `ZONE_DMA32` page is read at its physical address; `kci_lowmem` + `TSWEEP_ADDR` is the delivery path | U518 |
| 4 | Field 1 = 5 passes the gate and is dispatched, with no gate line | U519 |
| 5 | The setup handler returns 9 with the empty and the 1-entry scratch vectors, and prints no line of its own | U519, U521 |
| 6 | KCI code 6 is never answered (-110); the setup is a VII element, not KCI | U522 |
| 7 | `image_config`: carveout `0x93000000` -> virt `0x10000000` (16 MiB), `ns[0]` `0x12000000`/18 MiB, two 64 KiB mappings at `0x11000000`/`0x11010000` | `cat .../image_config` |
| 8 | The phone loads CP3A `7ea9100f...` (1,039,168 B, 925724637); `out/tpu/*.fw` is the A17 variant `52c1ccc...` (1,038,272 B, 539775951) | sha256 on phone and laptop (U524) |
| 9 | Nothing in the image references the gate, its caller or the handler vtable | U525, rev 98 |
| 10 | The stock HAL's element is code 11, `in.size 0x80`, at an iova, `word9 2`; the gate read 255 from it (an iova is not physical memory) | rev 98-99 logs |
| 11 | `hal-sync.bin`: root 20, vtable 10, field 0 = vector at 76 (length 0), field 1 = 5, field 2 = table with u32 4; `0xfff00000`/`0x100000` at 52 is orphan bytes | `tools/tpu-setup-payload.py --show` (U526) |
| 12 | `tpu-exec.py` runs the client as uid 1000, so `/dev/janeiro` must be 0666; `R` is the chroot path | U520 |

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B marked.

## 2. How the stack fits

Host page (mapped through the IOMMU, iova `0xffexxxx`) or `ZONE_DMA32` page
(physical, firmware-readable) -> 48-byte VII element in the group's command
queue -> firmware parses the input buffer -> gate -> handler -> response ring;
the driver wakes the group and userspace reads 24-byte responses.

The firmware's address space is not the host's: the image maps `0x10000000` ->
`0x93000000`, and the non-secure region `0x12000000` is 1:1. It reads low DRAM
identity, which is why a physical low page works and an iova does not. That is
the single most useful fact in this project.

## 3. The program to a working TPU

`S0` is done: power-up, firmware load, KCI, group, mapping, submit/response,
chroot, low-page delivery. Each later stage names its pass signal; nothing
advances on a log that is not new bytes.

**S1 - the setup handler accepts the command** (current). In order of
information gain per boot:

- **S1a (done, negative): the group/buffer state.** The stock HAL mapped a
  1 MiB device buffer, and `hal-sync`'s tail names DarwiNN's BAR size
  (`0xfff00000`/`0x100000`). Both tests failed for a reason of their own:
  `EDGETPU_ALLOCATE_DEVICE_BUFFER` returns -1 in this driver build (even with a
  1 MiB size, so the dmabuf path is unusable), and eight mapped buffers with
  the type-5 payload still answer 9 with no handler line. Buffer count is not
  the blocker (U528).
- **S1b (next, offline first): the payload schema.** Rebuild field 2 (today a table
  with u32 4) and field 0's vector as a vector of *tables*, not structs; use
  the HAL's builder (`libdarwinn_hal` `0x14de980`, `hal-builder.txt`) as the
  reference. One boot per shape; `tools/tpu-setup-payload.py` grows the
  variants.
- **S1c (one boot): the firmware image variant.** The HAL run of 2026-11-13
  loaded 539775951 (the A17 image); the phone now loads CP3A 925724637. If the
  A17 image has a working handler for its own HAL, that is measurable: copy it
  into `/lib/firmware/updates/google/`, reboot, run, revert. Name the image by
  sha256 in every result.
- **S1d (owner-gated, last): the stock oracle.** Capture the real setup
  exchange on stock Android ([TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md)): slot
  A is the way back, and a fresh NV backup follows that boot. This is the sure
  answer if S1a-c do not produce one.

**S2 - the scratch is published.** Pass: a second setup element logs `Setup is
already done, yet received another setup command.`, or any other command no
longer logs the gate line. Record the response code.

**S3 - an executable loads.** The model (or a register graph) goes into a
device buffer; the element carries the HAL's command code (the HAL's switch
uses 4/6/8/10/20/22/24/26/28) with the graph in the buffer. Use
`mini-fc.tflite` and the existing `mini-fc-*` artifacts, and the driver's
`vii-payload` dump to prove the graph bytes are at a readable address.

**S4 - invoke and compare.** Submit the invoke element with the input and
output buffers; compare against `mini-fc-cpu.bin` (the CPU reference). Pass:
byte-identical output, then `omamobile-tpu --selftest` 0.

**S5 - HAL integration.** Run the vendor HAL against a transport that puts
every firmware-parsed buffer at a physical low address (the driver's low-page
allocation, generalized), or keep our own client. The HAL is only useful if
its own setup works; do not gate S6 on it.

**S6 - service and benchmark.** `omamobile-tpu` starts the stack, runs the
self-test at boot, and exposes a benchmark; the final gate is a model
inference from a normal Omarchy process, with the session user (not root)
reaching the device.

## 4. Runbooks

### R0 - read-only baseline

```sh
tools/phone-ssh --fresh 'uname -r; cat /sys/class/power_supply/*/capacity | head -1;
  systemctl is-active omamobile-tpu omamobile-modem;
  cat /sys/kernel/debug/edgetpu/janeiro/image_config'
```

Stop if the battery is under 15 %.

### R1 - the one-power-up boot

```sh
tools/phone-ssh 'systemctl mask omamobile-tpu; systemctl stop omamobile-modem; sync; systemctl reboot'
# wait for a fresh SSH (about 25 s), then:
tools/phone-ssh 'modprobe janeiro; while [ ! -e /dev/janeiro ]; do sleep 0.5; done; chmod 666 /dev/janeiro'
```

The first `/dev/janeiro` opener owns the boot's only power-up. The unit stays
masked until the run ends.

### R2 - deliver a payload and submit it

```sh
CH=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "for d in dev proc sys; do mountpoint -q \$CH/\$d || mount --bind /\$d \$CH/\$d; done;
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro \$CH/dev/edgetpu"
tools/phone-ssh 'cat > /var/lib/omamobile-tpu/chroot/vendor/etc/setup.bin' < out/tpu/setup-scratch.bin
tools/phone-ssh 'D=/sys/kernel/debug/edgetpu/janeiro;
  cat /var/lib/omamobile-tpu/chroot/vendor/etc/setup.bin > $D/kci_payload;
  echo 4096 > $D/kci_lowmem; dmesg | grep kci_lowmem | tail -1'
# take the address from the log, then
tools/phone-ssh "R=/var/lib/omamobile-tpu/chroot TSWEEP_CODE=11 TSWEEP_SIZE=128 TSWEEP_ADDR=<phys>
  timeout 200 /root/tpu-exec.py run /vendor/bin/tpu-typesweep /vendor/etc/setup.bin 27 5 5"
```

Pass/fail comes from **new** dmesg lines and `rsp`'s word 2 low 16 bits.

### R3 - payload variants

```sh
tools/tpu-setup-payload.py --show out/tpu/hal-sync.bin
tools/tpu-setup-payload.py -o out/tpu/setup-scratch.bin --base 0x12000000 --size 0x1200000
```

### R4 - firmware analysis of the right image

```sh
tools/phone-ssh --fresh 'cat /lib/firmware/updates/google/edgetpu-janeiro.fw' > logs/tpu/fw/cp3a-7ea9100f.fw
sha256sum logs/tpu/fw/cp3a-7ea9100f.fw    # must be 7ea9100f...
# Capstone/disassembly: plan address = file offset + 0x10000000
```

## 5. Decisions and do-not-repeat

- **Name the firmware by sha256 before analysing or comparing it.** The phone
  loads CP3A `7ea9100f`; `out/tpu/*.fw` is the A17 image `52c1ccc`. Rev 105's
  first analysis used the wrong image.
- **Do not run another xref sweep** for the handler vtable; the object is
  built at runtime (rev 98, U525).
- **Do not point the element at an IOMMU iova** and expect the firmware to
  read it; use a `ZONE_DMA32` page (`kci_lowmem`) or a real low address.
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
  `tools/tpu-exec.py`, `tools/edgetpu-run.c`, `tools/tpu-capi-probe.c`,
  `tools/tpu-dba-client.c`, `tools/tpu-fwsetup.sh`.
- `logs/tpu/`: `fw/cp3a-7ea9100f.fw`, `image_config` dumps, every run log.
- `~/omamobile-kernel/wt-tpu-stable` (driver), `~/omamobile-kernel/edgetpu-janeiro`
  (vendor reference), `out/stock-a17/` and `/var/lib/omamobile-tpu/chroot`
  (private).
