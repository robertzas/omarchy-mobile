# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-16, rev 107.** Read `AGENTS.md`, then `device/cheetah/TPU-PLAN.md`
(plan of record). Live status: `device/cheetah/TPU-STATUS.md` (newest first).
Evidence: `device/cheetah/TPU-HISTORY.md` (the U-log; U529-U539 are this
session's).

**The setup works. No model has run and no inference is claimed.** A type-5
setup command with a **16 MiB** global scratch at `0xfe000000` returns status
**0**, and a second one returns 9 while the firmware logs
`ERR vii_handler_layer.cc:483 - Setup is already done, yet received another
setup command.` The blocker for three revisions was the scratch size: 1 MiB
never covers the publisher's app-context allocation, and that failure is
silent. The next stage is S3: loading an executable and invoking it.

## 1. The state in one screen

| Works | Evidence |
| --- | --- |
| Power-up, GSA firmware load (CP3A 925724637), KCI 11/2/5 | dmesg after the first opener |
| KCI OPEN_DEVICE/CLOSE_DEVICE/GET_USAGE (9/10/21) | dmesg |
| VII group create/finalize, buffer map, sync, element submit, response ring | `typesweep` runs |
| The firmware parses a FlatBuffer at a **physical** low address | U518 |
| The gate dispatches field 1 = 5 to the setup handler `0x100b2a20` | `buffer.h:28`, U533 |
| **The setup completes**: status 0, `[ctx+0x94]+0x14` set, second setup logs `vii_handler_layer.cc:483` | **U538** |
| The global scratch is registered (16 MiB at `0xfe000000`) | U538 |
| Two tools that resolve the image's addresses correctly (`tpu-xref.py`, `tpu-dis.py`) | U529 |

| Does not work | Evidence |
| --- | --- |
| A model load or an invoke | nothing sent yet (S3+) |
| A 1 MiB (or stock 1 MiB `0xfff00000`) scratch | silent 9, U538 |
| The A17 image with our payload | status 3, U539 |
| Repeating an element without a fresh seq | `vii_tracker.h:465`, U536 |

## 2. The address convention (read before any offline work)

The firmware file begins with a 4 KiB TPUF header that is **not mapped**. The
body is loaded at `0x10000000`, so

    runtime VA = file offset + 0x0FFFF000

Check it: `0x100eeefc` is "Setup is not done yet…" (file `0xefefc`). **Every
address in rev ≤ 105 is 0x1000 too high**; the gate is `0x10003360`. Two
pointer families: literal-pool words hold runtime VAs, while some table slots
hold `0x0FF0xxxx` = `runtime − 0x100000`; never consume one raw.

Use `tools/tpu-xref.py ADDR…` and `tools/tpu-dis.py ADDR [N]`. Do not run a
linear Capstone sweep (it desynchronises in data).

## 3. The gate, handler and publisher (as measured)

```
gate 0x10003360
  field1 = *(u8*)(table + ldrh(vtable+6))
  if [ctx+0x94]+0x14 == 0:            (not set up)
      if field1 == 5: call [ctx->vtable+0x68](ctx, field2 target)   (handler)
      else: log "Setup is not done yet received a command of type %d", return 9
  else: switch field1 1..7 (jump table); type 5 logs vii_handler_layer.cc:483, return 9

ctx->vtable = 0x100e41a4   (+0x68 = 0x100b2a21 setup handler, +0x58 first call)

setup handler 0x100b2a20
  if [ctx+0x94]+0x14 != 0: log "Setup is already done…", return 9
  parse field 2 target: count @52, { u64 base @56, u64 size @64 }
  status = publisher(ctx, base, size)
  if status == 0: [ctx+0x94]+0x14 = 1

publisher 0x100b2704(ctx, base, size)
  Buffer(base, size)                  <- buffer.h:28 logs an invalid one
  base must be >= 0x11000000 and base+size must not wrap 32 bits
  allocate [ctx+0xdc] bytes from the scratch   <- 1 MiB FAILS HERE, SILENTLY
  register the region, allocate 0xaf0 bytes of app context
```

The stock `hal-sync.bin` (128 B) decodes as root 20, vtable 10, field 1 = 5,
field 2 → a table at 44 whose field 0 is the scratch list: count 1 at 52, base
`0xfff00000` at 56, size `0x100000` at 64. **That pair can never be valid
here** (`base+size` wraps 32 bits), so rewrite the base.

## 4. The device and the build

- Pixel 7 Pro, `cheetah`, gs201, slot B marked, kernel
  `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`.
- Firmware: `/lib/firmware/updates/google/edgetpu-janeiro.fw`, sha256
  `7ea9100f…`, 1,039,168 B, 925724637 (CP3A). `out/tpu/*.fw` are A17
  (`52c1ccc…`). Hash before analysing. Keep `…fw.cp3a` as the restore copy.
- Driver: `~/omamobile-kernel/wt-tpu-stable/drivers/edgetpu`, the `janeiro`
  module. Chroot: `/var/lib/omamobile-tpu/chroot` (private). Clients run
  through `/root/tpu-exec.py` (keep the phone's copy in sync with `tools/`).
- Client build:

```sh
CL=~/.cache/omamobile/toolchain/clang-r596125/bin/clang
C=out/vendor-chroot-edgetpu/root
$CL --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
  -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
  -o out/tpu-client/tpu-typesweep tools/tpu-typesweep.c \
  -L$C/apex/com.android.runtime/lib64/bionic -L$C/system/lib64 -L$C/vendor/lib64 -llog -lc
```

## 5. The boot protocol (one power-up per boot)

```sh
tools/phone-ssh 'systemctl mask omamobile-tpu; systemctl stop omamobile-modem; sync; systemctl reboot'
# wait for uptime < 120 s, then retry `true` until sshd answers (it lags the boot)
tools/phone-ssh --fresh 'modprobe janeiro; while [ ! -e /dev/janeiro ]; do sleep 0.3; done; chmod 666 /dev/janeiro'
CH=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "for d in dev proc sys; do mountpoint -q \$CH/\$d || mount --bind /\$d \$CH/\$d; done;
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro \$CH/dev/edgetpu"
```

Validate every knob on the laptop first: an aborted run after `open()` costs
the boot. `kci_lowmem` frees the previous page, so **one payload per boot**.
Unmask and start the unit after the run, or leave it masked.

## 6. The reference run (the setup that works)

```sh
tools/tpu-setup-payload.py -o out/tpu/setup-fe-16m.bin --base 0xfe000000 --size 0x1000000
tools/phone-ssh "cat > $CH/vendor/etc/setup.bin" < out/tpu/setup-fe-16m.bin
D=/sys/kernel/debug/edgetpu/janeiro
tools/phone-ssh "cat $CH/vendor/etc/setup.bin > $D/kci_payload; echo 4096 > $D/kci_lowmem;
  dmesg | grep kci_lowmem | tail -1"          # take the phys
tools/phone-ssh "cd /root; R=$CH TSWEEP_CODE=5 TSWEEP_ADDR=<phys> TSWEEP_SIZE=4096 \
  TSWEEP_SCRATCH=0x1000000 TSWEEP_SCADDR=0xfe000000 TSWEEP_REPEAT=2 \
  timeout 150 /root/tpu-exec.py run /vendor/bin/tpu-typesweep /vendor/etc/setup.bin 27 5 5"
```

Expect `rsp 0x1 0x0 0xf000000 …` (status 0), `rsp 0x2 0x0 0xf000009 …`, then
the `vii_handler_layer.cc:483` line. `TSWEEP_SCRATCH` and `TSWEEP_SCADDR` are
**hex**; everything else decimal.

iova facts: a 4 KiB dummy takes `0xfffff000`; 1 MiB then lands at `0xffe00000`,
16 MiB at `0xfe000000` (the allocator aligns down and the top page is
reserved). The firmware-valid window is `[0x11000000, 0xFFFFFFFF)` with no
32-bit wrap, so `0xfff00000`+`0x100000` is never valid.

## 7. Traps that cost boots (all measured)

1. **A silent 9 from the publisher is a size.** Try a bigger scratch (16 MiB)
   before re-reading any parser.
2. **The response is the submitted slot.** `submit_elem` copies it to `g_last`
   before `g_idx++`; check word 0 equals the seq sent, or a stale slot reads as
   a plausible status (U537).
3. **Every element needs `seq = g_idx + 1` at submit time**; a stale seq logs
   `vii_tracker.h:465` and returns 9.
4. **One payload per boot**: `kci_lowmem` frees the old page on each write.
5. **`TSWEEP_SCRATCH`/`TSWEEP_SCADDR` are hex**; `TSWEEP_SIZE`, `TSWEEP_DUMMY`,
   `TSWEEP_REPEAT`, `TSWEEP_PADDR`, `TSWEEP_CODE` are decimal.
6. **The phone's `/root/tpu-exec.py` must be pushed** after editing
   `tools/tpu-exec.py`; its env whitelist drops unknown knobs silently.
7. **`/dev/janeiro` must be 0666** (`run` uses uid 1000).
8. **Userspace pages are not in the firmware's window**; only `ZONE_DMA32`
   (0x82-0x83xxxxxx). An iova is not physical memory.
9. **`event registration failed` is normal**; the client polls the ring.
10. **`kci_lowmem` copies `kci_payload` at allocation time**: write it first.
11. **`/tmp` is tmpfs**; run scripts live in `/root`.
12. **Hash the firmware first**; CP3A `7ea9100f…`.
13. **Status is `word2 & 0xffff`**; `retval` is a code address.
14. **Do not `rmmod`/`mknod`**; use the driver's node and module.
15. **Addresses: runtime = file + 0x0FFFF000.**
16. **Only new ring bytes count**; dmesg and the ring both carry the firmware's
    lines (`ERR <file>:<line> - <text>`).

## 8. The next actions, in order

1. **S3a: which type loads an executable.** Build one payload per type with
   field 1 = 1..7 (the gate's jump table) and watch the ring for a *new* line;
   a handler that parses field 2/3 names itself by logging on a malformed
   payload. One boot per type. Do not call a type "loaded" without that.
2. **S3b: place the graph.** The global scratch is 16 MiB at `0xfe000000`; the
   graph goes in it at an offset the firmware can address, named by the type's
   payload. `mini-fc.tflite` and the `mini-fc-*` artifacts are the targets.
3. **S4: invoke and compare** against `mini-fc-cpu.bin`, then
   `omamobile-tpu --selftest` 0.
4. **S5/S6**: HAL integration only if its own setup works over a transport
   that keeps parsed buffers at a low physical address; otherwise keep our
   client. The service runs the setup at boot and a self-test.

## 9. How to record results

- **TPU-HISTORY.md**: `### U<n>: <title>` with the commands, the exact log
  lines, the response words (seq checked) and what they prove. Next is U540.
- **TPU-STATUS.md**: a dated section at the top, one bullet per finding.
- **TPU-PLAN.md**: bump the revision, update the status line and the current
  sub-step.
- **This file**: update §1, §8 and the next U number.
- **Commit** with the temporary index so other people's staged files stay
  alone:

```sh
export GIT_INDEX_FILE=$(mktemp -u); git read-tree HEAD
git add -- device/cheetah/TPU-PLAN.md device/cheetah/TPU-STATUS.md \
  device/cheetah/TPU-HISTORY.md prompt.md tools/tpu-typesweep.c \
  tools/tpu-setup-payload.py tools/tpu-xref.py tools/tpu-dis.py tools/tpu-exec.py
git commit -m "TPU: …"
unset GIT_INDEX_FILE; git reset -q -- <the same paths>
```

Check the diff for identifiers first; `logs/` is gitignored. AI agents never
add `Signed-off-by:`.

## 10. Evidence index

| File | What it proves |
| --- | --- |
| `logs/tpu/s1l-16m-r3-20261116.log` | **setup status 0, then `vii_handler_layer.cc:483`** (U538) |
| `logs/tpu/s1k-16m-20261116.log` | the same with two submissions, true statuses |
| `logs/tpu/s1j-16m-20261116.log` | first 16 MiB run, pre-fix status print |
| `logs/tpu/s1h-20261116.log` | `vii_tracker.h:465` (stale seq) and the ring's growth (U536) |
| `logs/tpu/s1i-a17-20261116.log` | the A17 image's status 3 (U539) |
| `logs/tpu/s1e-run4-20261116.log` | `buffer.h:28` with the scratch base at the wrong offset (U533) |
| `logs/tpu/fw/cp3a-7ea9100f.fw` | the image the phone loads |

## 11. Safety and gates

- Reboots are covered; **stop the modem before every reboot**; announce screen
  effects; keep resets few (slot B is marked).
- Never write protected partitions; never touch `devinfo`, `persist`, `efs*`,
  `modem*`; never run an unsuffixed `fastboot flash`.
- The firmware swap is a file copy on userdata's root filesystem: keep the
  `.cp3a` copy, restore it (sha256 `7ea9100f…`), and reboot to reload.
- Do not claim a model or an inference until one runs.

## 12. Open questions

1. What is the minimum scratch size the publisher needs? (16 MiB works, 1 MiB
   does not; not bisected)
2. Which type loads an executable, and does it take the graph as `in` or as a
   named buffer in the scratch? (S3a)
3. What format does the firmware need for the graph (the `mini-fc` compiler's
   output and the HAL's compiler library are the candidates)?
4. Does the invoke need a separate output buffer in the scratch, or does the
   response carry it?

## 13. Files and tools

- `tools/tpu-typesweep.c`: element/payload/address/flag knobs, sync, true
  response read. Knobs: `TSWEEP_ADDR` (hex), `TSWEEP_SIZE` (dec),
  `TSWEEP_CODE`, `TSWEEP_DEV`, `TSWEEP_DEVSZ`, `TSWEEP_DUMMY`, `TSWEEP_FILL`,
  `TSWEEP_MAPFLAGS`, `TSWEEP_W3`, `TSWEEP_W9`, `TSWEEP_ELEM`, `TSWEEP_CODES`,
  `TSWEEP_SCRATCH` (hex), `TSWEEP_SCADDR` (hex), `TSWEEP_REPEAT`,
  `TSWEEP_PADDR`, `TSWEEP_PADDR_SWEEP`, `TSWEEP_SCAN` (hex).
- `tools/tpu-setup-payload.py`: decodes `hal-sync.bin`, rewrites count/base/
  size at 52/56/64 (`--base`, `--size`, `--entries`, `--show`).
- `tools/tpu-xref.py`, `tools/tpu-dis.py`: the offline image tools.
- `tools/tpu-exec.py`: the chroot runner (keep the phone's copy current).
- `out/tpu/setup-fe-16m.bin`: the working setup payload.
- `out/tpu-client/tpu-typesweep`: the built client.
