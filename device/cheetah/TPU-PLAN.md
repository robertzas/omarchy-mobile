<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-16, rev 104): **the transport, the firmware load, the kernel
driver and the userspace channel work; the firmware still refuses every
in-range command with status 9 and no model has run. No inference is claimed.**

Rev 100 answers the question rev 99 left: **the element's buffer address is a
firmware virtual address** (`0x41a8` is its DMA-sync helper, not the parser),
and **no host page can be named by it**: every anonymous page on the phone is
above 4 GB, outside the firmware's 32-bit window, and the on-device DRAM path
(`EDGETPU_ALLOCATE_DEVICE_BUFFER`) is not built in this kernel. The window's
`0x11000000` lower bound is the HSI0 MMIO base, so the check is coarse. The
open question is now the firmware's MMU map for `[0x11000000, 0xFFFFFFFF]`.

Rev 99 adds two decisive negatives. The element's buffer address is **validated
by the firmware** against `[0x11000000, 0xFFFFFFFF]`: an address below that
(the KCI scratch, `0x1015c000`) returns status `0xad` and never reaches the
gate, so the descriptor is read and the scratch cannot be used as a probe. And
`EDGETPU_MAP_COHERENT` on the payload mapping changes nothing (gate, `9`,
type 0), which closes the non-coherent-mapping explanation. The open question
is now the element's remaining words: the delegate's working element carries
`word9 = 2` where ours carries 0.

Rev 98 closed the two routes rev 97 left open and narrowed the gate to three
mechanisms. `adopt_running_fw=1` found **no pre-Linux image** (GSA state 0), so
the bootloader handoff does not exist on this phone. The setup handler's vtable
was located exactly (`0x100e5408`, slot 2), but nothing in the image references
it: no literal word and no `adrp`/`add` pair. And a filled `0xFF` page, a
`code << 16` sweep 0..32, and a second descriptor all still printed `type 0`,
while the driver's own read-back proved the page and its bytes are valid. The
remaining question is no longer "what should userspace send" but **how the
firmware reaches the buffer at all**: the group's PASID/VCID mapping, a
firmware-side saved buffer, or the element's remaining flags.


Rev 103 corrects rev 102: no setup command has been accepted. rev 102 rested on
`setup5-20261116.log`, where `kci_send 0` (`KCI_CODE_ACK`) was followed by
`typesweep: cannot open the payload`, so no element reached the firmware and
the absent gate line was absent traffic. Every element submission on record
with the HAL's payload answers `rsp ... 0xf000009 ...`, whose low 16 bits are
KCI code 9, `KCI_ERROR_FAILED_PRECONDITION` (U467); `0x100165cd` is padding the
firmware does not clear. `kci_lowmem` is in the driver and in the running
module, but no log under `logs/tpu/` carries a `kci_lowmem` line: the low-page
delivery was built, never run. The pool print does settle the scratch:
`0x1015c000` maps to physical `0x9205c000`, and submitting that address
answers `0xad`, the below-`0x11000000` rejection, so the firmware validates the
element's address before it reads. The stock HAL still reaches its virtual
device, a 1 MiB buffer and KCI 9/10/21, then stops at `Sync VII command failed:
error_code=9`.

Rev 104 delivered the setup element from a page the firmware reads, and the
gate let it through. A `ZONE_DMA32` page at physical `0x82f71000`, filled with
0xff, logs `Setup is not done yet received a command of type 255`: the
firmware reads low DRAM identity-mapped and `kci_lowmem` is a working delivery
path. The same address carrying `hal-sync.bin` (field 1 = 5), at `0x82ebb000`,
logs no gate line at all: the command was dispatched, not refused. The
response is still `rsp ... 0xf000009 ...` (code 9) and the setup handler logs
none of its own lines, so it refuses the payload's contents before its scratch
check. The low-address class is closed; what remains is what the setup
FlatBuffer must contain (R-g).
## 0. Load-bearing facts (one row per measurement)

| # | Finding | Evidence |
| --- | --- | --- |
| 1 | **The gate's `type %d` is not a constant.** `0` for every synthetic payload, `255` for the stock HAL's own command. | `grep -rho "command of type [0-9]*" logs/` |
| 2 | **The gate is a FlatBuffer reader.** Entry `0x10004360`: `r7` validator result, `r8 = r7 + *(u32*)r7`, `r3 = r8 - *(u32*)r8`, printed value `object[vtable[6]]` = field 1. `0x444c` requires **5**. | `logs/tpu/parse_fn_asm.txt` |
| 3 | **The status-9 source** is `FUN_100bd9b8`: `+0x159` clear → 9; set → clear and publish the global scratches (`+0x158` set, `+0xd0 != 3`, size class 14-16). `+0x159` is a pending-publish latch. | Ghidra `logs/tpu/ghidra95.log` |
| 4 | **The setup handler is `0x100c16f0`**, reached only through a vtable. Rev 98 located that vtable: **`0x100e5408`** (a second copy at `0x100e54dc`), handler at **slot 2**, next methods `0x100b8f45`, `0x100c1465`, `0x100c0c35`, `0x100bc9b9`, … (26 entries). The two words before the base (`0x0ff03151`, `0x0ff0311d`) are not code. | byte search for the Thumb pointer `0x100c16f1`, then the window |
| 5 | **Nothing references that vtable statically.** No 4-byte word `0x100e5400`/`0x100e5408`, no `adrp`+`add` pair computing it, no `movz`/`movk` pair. The object is built in a way a linear scan does not cover (constructor in init, or a table the loader patches). | rev 98 Capstone sweeps |
| 6 | **`adopt_running_fw=1` has nothing to adopt.** After a clean boot `GSA state before power-up: 0` (INACTIVE), the driver powered up its own firmware (`GSA state=2`) and logged no `adopting`. There is no bootloader/Trusty TPU image to keep. | `logs/tpu/adopt-20261116.log` |
| 7 | **The wire is right.** The driver's dump shows `vii-elem` with our seq, address, size and both descriptors, and the payload bytes following `TSWEEP_FILL`. `EDGETPU_SYNC_BUFFER` returns 0. | `logs/tpu/fill2-20261116.log`, `vii-payload` lines |
| 8 | **A filled `0xFF` page still parses as type 0.** `TSWEEP_FILL=255`, `size 0x1000`, at `0xffffe000` and (with 300 dummy pages) at `0xffed3000`. The 255s in the older delegate runs came from an `0xFF` page, so this separates "read zeros" from "did not read this buffer"; the latter fits better. | `logs/tpu/fill2-20261116.log`, `dummy-20261116.log` |
| 9 | **The VII code field is `command << 16`.** The delegate's element word 2 is `0x000b0000`, not 0. Every earlier "code sweep" 0..20 named command 0. A sweep `code = v << 16`, v = 0..32, with a filled page, produced 33 fresh firmware lines, all `type 0`. | `logs/tpu/chain-delegate2.log`, `codeshift-20261116.log` |
| 10 | **The delegate element differs in one more word.** Delegate: `word2 0x000b0000`, `in.addr 0xffefc000`, `in.size 0x80`, `word9 0x00000002`. Ours: `word2 0`, `word9 0`. Its payload was a real FlatBuffer (root 20, vtable 10) and the firmware printed 255; ours is not read. | `chain-delegate2.log`, `gate2-20261115.log` |
| 11 | **The mapping itself is valid.** The driver's `vii-payload` dump reads the page back through `iommu_iova_to_phys` at submission and prints `ffffffff` for a filled page at `0xffed3000`. So the page, the iova and the default-domain translation are all real. | `dummy-20261116.log` |
| 12 | **Two tool traps, again.** `tpu-exec.py` drops env vars not on its whitelist (now `TSWEEP_*`); `/tmp` on the phone is tmpfs and is empty after a reboot (scripts go in `/root`). | `fill-20261116.log`, `codeshift-20261116.log` |
| 13 | **The debugfs files live under the device directory**, `/sys/kernel/debug/edgetpu/janeiro/` (`kci_scratch`, `kci_dma`, `kci_payload`, `kci_send`, `kci_result`, `viiq`, `mappings`, …), not at `/sys/kernel/debug/edgetpu/` (which holds `cooling/`, `power/`, and the `edgetpu-soc` symlink). | `find /sys/kernel/debug -name kci_scratch` |
| 14 | **The KCI path proves the firmware reads driver buffers at `0x101xxxxx`.** KCI 11/21 and the debugfs `kci_send` all work; the scratch allocation is an iremap page whose TPU address is logged. That gives a buffer the firmware is known to read, for the next experiment. | KCI boot log, `edgetpu-fs.c` `kci_scratch`/`kci_send` |

The stack, the transport and the GXP/KCI closure (rev 95 §2-§3.4, U476) are
unchanged and are not repeated here. Kernel
`7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B marked. Firmware CP3A,
1,039,168 B, sha256 `7ea9100f…`.

## 1. How this plan runs

- **One change per boot. Name the result before the next boot.**
- **One TPU power-up per boot.** The first `/dev/edgetpu` opener powers the
  island and the last close powers it down; a second open times out (U381).
  Mask `omamobile-tpu`, reboot, `modprobe janeiro`.
- **The node's major is dynamic** (501/502/505 seen). Wait for `/dev/janeiro`.
- **The firmware's own log is the only oracle**, and only *new* ring bytes
  count (`tpu-typesweep` prints exactly those).
- **Owner gates** stay per-step human gates: slot A, `--set-active`, flashes,
  bootloader/radio/`devinfo`/`persist`/`efs*`/`modem*`/`vbmeta` writes.
  Reboots, slot-B `push`, the firmware path and the chroot are covered.
- **Stop the modem before every reboot; announce anything that changes the
  screen.**
- **Containment.** Every userspace call is bounded by `timeout`; the chroot's
  `/dev`, `/proc`, `/sys` are bind-mounted and `/dev/edgetpu -> janeiro`.

## 2. The gate, after rev 98

The gate refuses ordinary VII commands while the firmware has not published its
global scratches. The producer must make `+0x158`/`+0x159` run, and the handler
it calls parses a FlatBuffer whose field 1 must equal 5.

What rev 98 adds to the picture:

1. **The handler is reachable only through its vtable**, and that vtable is not
   referenced by any static word or address computation in the image (§0 row
   5). The call is therefore either from the firmware's own init (a
   constructor-time registration) or from code reached through a table the
   loader fixes up. **Do not re-run another xref sweep**; the next offline step
   is a function-boundary analysis around the vtable's neighbours or a
   relocations-aware load in Ghidra.
2. **Userspace cannot make the firmware see the page by changing what it
   writes.** The page, the sync, the code, the address and the descriptors are
   all verified (§0 rows 7, 8, 11), yet the parse sees zeros. Either the
   firmware's DMA uses a translation the driver does not populate (PASID/VCID
   mismatch), or it reads a buffer that is not the element's input (a
   firmware-side saved buffer / the global scratch), or the remaining element
   words gate the input.
3. **The element is validated, so the descriptor is live.** Pointing the
   element at the KCI scratch (`0x1015c000`) returns `0xad` with no gate line,
   which is exactly what the decoded check `addr - 0x11000000 <= 0xEEFFFFFF`
   does to an address below `0x11000000`. The firmware reads the buffer fields;
   the zeros at `0xffexxxx` are therefore not an ignored descriptor. The
   accepted window is `[0x11000000, 0xFFFFFFFF]`, so the scratch cannot be used
   as a probe and the mapping question must be answered inside the window
   (U505).
4. **The map attribute is not the cause.** `map[3] = 1 << 9`
   (`EDGETPU_MAP_COHERENT`) on the payload leaves gate `9`, type 0. The
   non-coherent-mapping hypothesis is closed (U506).
5. **What is left is the element's own words.** The delegate's element has
   `word2 0x000b0000`, `in.addr 0xffefc000`, `in.size 0x80`, `word9 2`; ours
   has `word9 0` and `in.size 0x1000`. A parser read around `0x41a8` names what
   `word3`, `word9` and `word11` select, and a one-boot test sets `word9`.

## 3. Routes, in order

### R-a (done, U505): the element points at the KCI scratch

Answered: the scratch is rejected with `0xad` before dispatch, proving the
firmware validates the element's buffer address against
`[0x11000000, 0xFFFFFFFF]`. The scratch is out, and the path is not ignored.

### R-d (next, one boot): match the delegate's element words

The delegate's working element differs from ours in `word9 = 2` and
`in.size = 0x80`. Test `TSWEEP_W9=2` on our page (and, in a second boot, the
same with `TSWEEP_SIZE=0x80`). If either prints a type, the field is the gate
on the input. Tested 2026-11-16: `TSWEEP_W9=2` still gates and prints type 0
(U507), so the words are not it. In parallel (offline), read the parser around `0x41a8` to name
`word3`, `word9` and `word11` from the code instead of by bisection.

### R-e (next): name the firmware's VA-to-PA map

The driver knows `etmdev->shared_mem_paddr` and `EDGETPU_POOL_MEM_OFFSET`; a
one-line `etdev_info()` in `edgetpu_iremap_pool_create()` and in the
`kci_scratch` debugfs handler prints them with the scratch's `tpu_addr`. With
those three numbers the scratch's physical address is exact, and a marker
payload tells whether the firmware reads physical memory (VA=PA) or an offset
mapping. Build just the `janeiro` module, push it, one boot. Do not infer the
address from `0x91e00000 + 0x100000` again (U513).

### R-f (done, U518-U519): deliver from a low page

The control run (0xff at phys `0x82f71000`) logs type 255, so the firmware
reads `ZONE_DMA32` memory at its physical address. `hal-sync.bin` at
`0x82ebb000` logs no gate line and answers code 9 with no handler log: the gate
passes field 1 = 5 and the setup handler refuses the contents.

### R-g (next, offline first): what the setup payload must contain

The handler (`0x100c16c0`) returns FAILED_PRECONDITION without one of its
lines. Its first callee is `0x100be104` (U465). Decode the 128-byte command
(root 20, vtable 10, field 1 = 5 at byte 27, field 2 at +12 pointing to a table
at 44 whose field 0 is 1, with an `0xfff00000` / `0x100000` pair at 52/60)
against what the handler reads, then name the global scratch descriptor.
U468's non-secure region (`0x12000000`, 18 MB, 1:1) is the candidate scratch;
`0xfff00000` is the A17 legacy address and is not mapped here.

Pass: the handler's own line ("No global scratches were provided in setup
command", "Global scratch is too small ...") or a response code other than 9.
One boot per payload.


### R-b: the firmware-side saved buffer or global scratch

The gate's own messages name "global scratches" and a "fallback array
allocator". The handler's publish step reads them from `[this+0x214]+0x148`
with a size class of 14-16. If R-a shows the descriptor is ignored, find where
`+0x214` is filled (the same vtable object) — that is the buffer the gate
actually parses.

### R-c: the init caller (offline, deeper)

The vtable at `0x100e5408` is the one object to explain. Load the image in
Ghidra with the proper load base and look for the constructor of the object that
carries this vtable: its `this` is the object whose `+0x214`/`+0x158`/`+0x159`
the gate reads. A relocations-aware load (or a scan for `movw/movt` pairs that
build `0x100e5408` in two steps) is the next method, not another linear sweep.

### R-d (owner-gated, last): the stock oracle

`TPU-STOCK-ORACLE.md`. A debuggable stock/userdebug build (the factory image is
`user`), slot A the way back, a fresh NV backup afterwards. It names the first
VII element, its code word and its buffer address in one capture.

## 4. Program

| # | Step | Pass signal |
| --- | --- | --- |
| P0 | Read-only baseline: `uname -r`, uptime, battery, `omamobile-tpu --json` | `ok`, battery ≥ 15 % |
| P1 | Mask the unit, stop the modem, reboot, `modprobe janeiro`, symlinks before the first opener | `/dev/janeiro` present, one power-up |
| P2 | **R-a:** allocate `kci_scratch` (4096), `kci_dma=1`, write the stock payload to `kci_payload`, `kci_send` 0, read the logged `tpu_addr`, submit the element with `TSWEEP_ADDR=<addr> TSWEEP_SIZE=4096 TSWEEP_FILL=255` | a printed type other than 0 (255 or 5) |
| P3 | If P2 prints 0: **R-b** — find what fills `+0x214`; if it is a firmware buffer the driver should provide, feed it | the handler's "Setup is already done" line |
| P4 | If P2 prints 255/5: **the mapping is the bug.** Compare the group's PASID with the VCID the firmware was told (`OPEN_DEVICE priv/vcid`), and read `mappings`/`viiq` debugfs | PASID == VCID, or a patch that makes them equal |
| P5 | **R-c:** the vtable's constructor (Ghidra, relocations-aware) | `this` and the `+0x214` producer named |
| P6 | After the gate opens: publish path (`+0x159`), then `edgetpu-run` register-graph + invoke against the CPU reference | correct output, `omamobile-tpu --selftest` 0 |
| P7 | Only if all stall: **R-d** (owner-gated) | the exact stock element and buffer |

## 5. Runbooks

### R0: read-only baseline

```sh
tools/phone-ssh --fresh 'uname -r; cut -d" " -f1 /proc/uptime; omamobile-tpu --json'
tools/phone-ssh --fresh 'systemctl is-active omamobile-tpu omamobile-modem'
tools/phone-ssh --fresh 'cat /sys/class/power_supply/*/capacity | head -2'
```

Stop if the JSON is not `ok` or the battery is under 15 %.

### R1: clean reboot (announce it; stop the modem first)

```sh
tools/phone-ssh 'systemctl stop omamobile-modem'          # ~40 s, ends "failed" by design
tools/phone-ssh 'systemctl stop omamobile-tpu; systemctl mask omamobile-tpu'
tools/phone-ssh 'sync; systemctl reboot'
# after it returns: uptime < 150 s, unit inactive, modem active
```

If USB does not return: **stop**. Ask the human for Power ~30 s + Power
(fastboot: Volume Down + Power ~20 s).

### R2: experiment precondition

```sh
tools/phone-ssh 'modprobe janeiro; i=0; while [ ! -e /dev/janeiro ] && [ $i -lt 40 ]; do sleep 0.5; i=$((i+1)); done; ls -l /dev/janeiro'
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "for d in dev proc sys; do mountpoint -q $R/\$d || case \$d in dev) mount --bind /dev $R/dev;; proc) mount -t proc proc $R/proc;; sys) mount --bind /sys $R/sys;; esac; done; \
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc; \
  ln -sfn janeiro $R/dev/edgetpu; ln -sfn janeiro $R/dev/edgetpu-soc; chmod 660 /dev/janeiro"
```

Create the symlinks **before** the first opener. Run scripts go in `/root`
(`/tmp` is tmpfs and is wiped by the reboot).

### R3: build and push the sweep tool

```sh
CL=~/.cache/omamobile/toolchain/clang-r596125/bin/clang
C=out/vendor-chroot-edgetpu/root
$CL --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
    -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
    -o out/tpu-client/tpu-typesweep tools/tpu-typesweep.c \
    -L$C/apex/com.android.runtime/lib64/bionic -L$C/system/lib64 -L$C/vendor/lib64 -llog -lc
tools/phone-ssh 'cat > /var/lib/omamobile-tpu/chroot/vendor/bin/tpu-typesweep; chmod 755 /var/lib/omamobile-tpu/chroot/vendor/bin/tpu-typesweep' \
  < out/tpu-client/tpu-typesweep
tools/phone-ssh 'cat > /root/tpu-exec.py; chmod 755 /root/tpu-exec.py' < tools/tpu-exec.py
```

### R4: the scratch-buffer experiment (P2, one boot)

```sh
D=/sys/kernel/debug/edgetpu/janeiro
echo 4096 > $D/kci_scratch                                  # logs "kci_scratch size ... tpu_addr 0x..."
A=$(journalctl -k -b | sed -n 's/.*kci_scratch size [0-9]* tpu_addr \(0x[0-9a-f]*\).*/\1/p' | tail -1)
echo 1 > $D/kci_dma
cat /var/lib/omamobile-tpu/chroot/vendor/etc/hal-sync.bin > $D/kci_payload
echo 0 > $D/kci_send                                        # copies the payload into the scratch
R=/var/lib/omamobile-tpu/chroot
TPU_TIMEOUT=400 PRELOAD="/system/lib64/libnosid.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so" \
  TSWEEP_ADDR=$A TSWEEP_SIZE=4096 TSWEEP_FILL=255 TPU_UID=0 TPU_GID=0 \
  timeout 200 /root/tpu-exec.py run /vendor/bin/tpu-typesweep /vendor/etc/hal-sync.bin 27 5 5
journalctl -k -b --since "-3 min" | grep -E "command of type|vii-elem|kci_send code"
```

Pass: a type other than 0. Stop on `TIMEOUT`, a firmware reload, or a missing
`kci_send code` line. The scratch is an iremap address (`0x101xxxxx`); the
gate is known to reject none of the addresses this project has mapped, so a
`0` here means the descriptor is not used, not that the address is wrong.

### R5: Ghidra (laptop)

```sh
mkdir -p /tmp/ghidra-tpu98
/opt/ghidra/support/analyzeHeadless /tmp/ghidra-tpu98 tpu \
  -import logs/tpu/fw/edgetpu-janeiro.fw -processor ARM:LE:32:v7 \
  -loader BinaryLoader -loader-baseAddr 0x10000000 \
  -scriptPath logs/tpu/ghidra -postScript CreateFuncs.java
```

Address convention: plan address = file offset + `0x10000000` (the 4 KiB
header means the true link address is `0x1000` lower; keep the plan's numbers).
Set TMode, decompile from a function entry, and expect the `0x0ff02fxx`
switch-table artifact. A linear sweep desyncs in data.

## 6. Decisions and do-not-repeat

- **Do not run another payload-byte, code, element-byte or union-type sweep.**
  The wire is verified; the answer did not move (U498-U502).
- **Do not point the element at a user page again to test readability.** Use
  the KCI scratch (R4) or the delegate's exact element words.
- **Do not expect a bootloader handoff.** `adopt_running_fw=1` measured GSA
  state 0 (U500).
- **Do not read the debugfs files at `/sys/kernel/debug/edgetpu/`;** the
  device files are under `/sys/kernel/debug/edgetpu/janeiro/`.
- **Do not put run scripts in `/tmp`;** it is tmpfs and the reboot clears it.
- **Do not trust an env knob without seeing it on the wire** (`tpu-exec.py`
  whitelist, the old `+10` byte corrupting the code).
- **Do not probe with an unmapped iova** (U455: firmware Data Abort + reload).
- **Do not compare a whole response word against a code.** The status word is
  `0xf000009`; use `word2 & 0xffff`.
- **Do not read the ring's stale entries as the run's result.** Read new bytes
  only.
- **Do not call `0x100c16c0` the handler entry**; it is `0x100c16f0` (Thumb
  pointer `0x100c16f1`).
- **Do not `mknod`, do not `rmmod`/`insmod`, do not open while
  `omamobile-tpu.service` is active.**
- **Do not patch the firmware** (GSA authentication + `BodyHash`).
- **Do not claim a model or an inference until one runs.**
- **Stop the modem before every reboot; keep resets few (slot B is marked);
  document every negative.**

## 7. References

- [TPU-STATUS.md](TPU-STATUS.md): live status, newest first.
- [TPU-HISTORY.md](TPU-HISTORY.md): the U-log (evidence, not instructions).
- [TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md): the owner-gated capture.
- `prompt.md`: the handoff with commands and the current state.
- `tools/tpu-typesweep.c` (payload/element/address/flag knobs, sync, response
  print), `tools/tpu-exec.py`, `tools/edgetpu-run.c`,
  `tools/tpu-setup-payload.py`, `tools/tpu-dba-client.c`, `tools/tpu-capi-probe.c`.
- `logs/tpu/`: firmware, strings, `parse_fn_asm.txt`, `handler_asm.txt`,
  Ghidra scripts/logs and every sweep log (private).
- `~/omamobile-kernel/wt-tpu-stable`, `out-tpu-stable`: kernel and builds.
- `~/omamobile-kernel/edgetpu-janeiro`: the A17 driver source.
- `out/stock-a17/janeiro.ko`, `out/tpu-client/libdarwinn_hal.cp3a.so`
  (private vendor blobs).
- `/var/lib/omamobile-tpu/chroot`: the CP3A vendor chroot (private).
