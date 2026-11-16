# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-16, rev 104.** Read `AGENTS.md`, then
`device/cheetah/TPU-PLAN.md` (the plan of record, rev 104). Live status:
`device/cheetah/TPU-STATUS.md` (newest first). Evidence:
`device/cheetah/TPU-HISTORY.md` (U-log; U500-U504 are this session's).

**The goal is not met: no model has run and no inference is claimed.** The
transport, firmware load, driver and userspace channel work. The firmware
refuses the HAL's sync with status 9 (`0xf000009`) and the gate's own line says
"Setup is not done yet received a command of type 0".

Rev 98 did not open the gate, but it moved the question from **what userspace
sends** to **how the firmware reaches the buffer**, and it removed two large
branches from the search tree.

## 1. What rev 98 established (five boots, hard evidence)

1. **`adopt_running_fw=1` has nothing to adopt.** A clean boot reports
   `GSA state before power-up: 0` (INACTIVE); the driver powers up its own
   firmware (`GSA state=2`) and never logs `adopting`. There is no
   bootloader/Trusty TPU image on this phone. **The bootloader-handoff route is
   closed.**
2. **The setup handler's vtable is located.** `0x100e5408` (second copy at
   `0x100e54dc`), handler at slot 2 (`0x100c16f1`), 26 entries. The two words
   before the base are not code.
3. **Nothing references that vtable statically**: zero literal words
   (`0x100e5400`/`0x100e5408`), zero `adrp`+`add` pairs, zero `movz`/`movk`
   pairs. The object is built where a linear scan does not reach. **Do not run
   another xref sweep**; use a relocations-aware Ghidra load or function
   boundaries.
4. **The wire is verified and the page is valid.** The driver's `vii-elem`
   dump shows our seq/address/size and both descriptors; its `vii-payload`
   dump reads the page back through `iommu_iova_to_phys` and prints the bytes
   we wrote (`ffffffff` for a filled page). The sync returns 0.
5. **A filled `0xFF` page still parses as type 0** — at `0xffffe000` and at
   `0xffed3000` (300 dummy pages first), with `size 0x80` and `size 0x1000`.
   The 255s in the older delegate logs came from an `0xFF` page, so "the
   firmware read zeros" and "the firmware did not read this buffer" are now
   distinguishable, and the second fits.
6. **The VII code field is `command << 16`.** The delegate's word 2 is
   `0x000b0000`; every earlier code sweep (0..20 raw) named command 0. A sweep
   `v << 16`, v = 0..32, produced 33 fresh firmware lines, all `type 0`.
7. **The delegate's element differs in `word9 = 2`** as well as the code word;
   its payload is a real FlatBuffer (root 20, vtable 10) and the firmware
   printed 255.
8. **The debugfs files are under the device directory**:
   `/sys/kernel/debug/edgetpu/janeiro/{kci_scratch,kci_dma,kci_payload,kci_send,kci_result,viiq,mappings,…}`.
   `/sys/kernel/debug/edgetpu/` only holds `cooling/`, `power/` and the
   `edgetpu-soc` symlink.
9. **A buffer the firmware is known to read exists**: the KCI scratch is an
   iremap page (`0x101xxxxx`), filled from `kci_payload` after `kci_dma=1`, and
   KCI commands aimed at it are answered.

## 2. The next experiment (one boot, R4 in the plan)

Point the VII element at the **KCI scratch**, not a user page. The tool takes
`TSWEEP_ADDR`/`TSWEEP_SIZE`; the scratch is filled through debugfs.

```sh
D=/sys/kernel/debug/edgetpu/janeiro
echo 4096 > $D/kci_scratch
A=$(journalctl -k -b | sed -n 's/.*kci_scratch size [0-9]* tpu_addr \(0x[0-9a-f]*\).*/\1/p' | tail -1)
echo 1 > $D/kci_dma
cat /var/lib/omamobile-tpu/chroot/vendor/etc/hal-sync.bin > $D/kci_payload
echo 0 > $D/kci_send
R=/var/lib/omamobile-tpu/chroot
TPU_TIMEOUT=400 PRELOAD="/system/lib64/libnosid.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so" \
  TSWEEP_ADDR=$A TSWEEP_SIZE=4096 TSWEEP_FILL=255 TPU_UID=0 TPU_GID=0 \
  timeout 200 /root/tpu-exec.py run /vendor/bin/tpu-typesweep /vendor/etc/hal-sync.bin 27 5 5
journalctl -k -b --since "-3 min" | grep -E "command of type|vii-elem|kci_send code"
```

**Pass:** a printed type other than 0. **Then** the failure is in the user
mapping and the next step is P4: compare the group's PASID with the VCID the
firmware was told (`OPEN_DEVICE priv/vcid` in the journal), and read the
`mappings`/`viiq` debugfs files.

**A `0` instead** means the firmware does not use the element's input
descriptor. Then the work moves to what fills the object at `[this+0x214]`
(the global-scratch publish path in `FUN_100bd9b8`) — plan R-b — and to the
vtable's constructor — plan R-c.

**Stop:** `TIMEOUT` on every submission, a firmware reload, or no
`kci_send code` line (the debugfs write did not take).

## 3. Hardware rules

- **One TPU power-up per boot.** The first `/dev/edgetpu` opener powers the
  island; the last close powers it down; a second open times out (`-110`).
  Mask `omamobile-tpu`, reboot, `modprobe janeiro`.
- **Reboot recipe (works, ~15 s to USB):** `systemctl stop omamobile-modem`,
  `sync; systemctl reboot`, poll `tools/phone-ssh --fresh` every 5 s. If USB
  does not return, send nothing more and ask for Power ~30 s + Power
  (fastboot: Volume Down + Power ~20 s).
- **After the reboot:** `modprobe janeiro`, wait for `/dev/janeiro`, create the
  `/dev/edgetpu` and `/dev/edgetpu-soc` symlinks (host and chroot) **before**
  the first opener.
- **Run scripts live in `/root`**, not `/tmp` (tmpfs; the reboot wipes it).
- **Battery:** stay above ~15 %; the phone is on USB.
- **Announce screen effects; stop the modem before every reboot.**

## 4. Tools and their knobs

| Tool | State |
| --- | --- |
| `tools/tpu-typesweep.c` | Payload byte sweep, `TSWEEP_ELEM`, `TSWEEP_CODES` + `TSWEEP_CSHIFT`, `TSWEEP_FILL` (whole page), `TSWEEP_DUMMY` (pages to shift the iova), `TSWEEP_ADDR`/`TSWEEP_SIZE` (fixed element buffer, skips the page), per-submission sync and `rsp` print. |
| `tools/tpu-exec.py` | Chroot runner. Its env whitelist now carries every `TSWEEP_*` above. **The phone copy is `/root/tpu-exec.py`; re-push after editing.** |
| `tools/edgetpu-run.c` | `seq`, `codesweep`, `cmdsweep`, `bytesweep`, `mapped`, `payload`, `scratch`. |
| `tools/tpu-setup-payload.py` | A17 HAL FlatBuffer layout; `--scratch` names the ranges. |
| `tools/tpu-dba-client.c`, `tools/tpu-capi-probe.c` | Delegate/DBA probes (routes closed, kept for the record). |
| `logs/tpu/` | Private: firmware, strings, listings, Ghidra scripts, every sweep log. |

## 5. Traps (each has cost a session)

- **An env knob you cannot see on the wire is not set.** `tpu-exec.py` drops
  unknown vars; confirm with the `vii-elem`/`vii-payload` dump.
- **The element is 48 bytes: `u64 seq; u32 code; u32 flags; Buffer in; Buffer
  out`**, `Buffer = {u64 address; u32 size; u32 flags}`. The code field is
  `command << 16`. Writing a byte at `+10` corrupts it.
- **The payload must be synced for the device** after any CPU write
  (`EDGETPU_SYNC_BUFFER`, `_IOW(0xED,16,32)`, flags 1).
- **`ring_type` reads the whole boot's ring**; read only the new bytes.
- **Never compare a whole response word against a code**: `0xf000009`, use
  `word2 & 0xffff`.
- **Never probe with an unmapped iova** (firmware Data Abort + reload).
- **Debugfs:** device files are under `/sys/kernel/debug/edgetpu/janeiro/`.
- **Ghidra:** set TMode, decompile from a function entry, expect the
  `0x0ff02fxx` switch-table artifact; a linear sweep desyncs.
- **Do not `rmmod`/`insmod` janeiro, `mknod`, or open while
  `omamobile-tpu.service` is active.**

## 6. State files and ownership

- Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B marked.
- Firmware `edgetpu-janeiro.fw`, 1,039,168 B, sha256 `7ea9100f…`.
- Chroot `/var/lib/omamobile-tpu/chroot`: CP3A HAL, payloads, `tpu-typesweep`.
- `omamobile-tpu.service` is **masked** during experiments; unmask and start it
  to return the phone to normal.
- Private, never commit: the NV backup, `logs/tpu/` firmware and vendor blobs,
  MACs/serials/IMEIs.

## 7. Working rules

1. One experiment, one boot, one U-record in `TPU-HISTORY.md` and one
   paragraph in `TPU-STATUS.md`.
2. Name the pass signal before running.
3. Document every negative; rev 98's five boots each closed a branch.
4. Owner gates (AGENTS.md §1) stay: slot A, `--set-active`, flashes,
   bootloader/radio/`devinfo`/`persist`/`efs*`/`modem*`/`vbmeta` writes.
   Reboots, slot-B `push`, the firmware path and the chroot are covered.
5. Stop the modem before a reboot; announce anything that changes the screen.

## 8. Results since rev 98 (U505-U506)

- **The KCI scratch is rejected with `0xad`**, two boots, no gate line. The
  firmware validates `addr - 0x11000000 <= 0xEEFFFFFF`, so the VII buffer
  window is `[0x11000000, 0xFFFFFFFF]`; `0x1015c000` is below it. The
  descriptor is therefore read and checked, and the scratch discriminator is
  closed. Do not retry it.
- **`TSWEEP_MAPFLAGS=512` (coherent) changes nothing**: gate, `0xf000009`,
  type 0. The non-coherent mapping theory is closed.
- **Next**: the element's remaining words. The delegate's element has
  `word9 = 2`, ours 0. Run `TSWEEP_W9=2` (tool knob to add) on a `0xFF` page,
  one boot, and read the parser around `0x41a8` for what word3/9/11 select.
  The gate's own line is the pass signal: any type other than 0.
  Tested: `TSWEEP_W9=2` still gates, type 0 (U507). Next: the translation the
  firmware's read uses (PASID/VCID/domain), or `[this+0x214]` as the real input.

## 9. Rev 100: the address is a firmware VA (U508-U511)

- `0x41a8` is the firmware's DMA-sync helper: bounds check `>= 0x11000000`,
  `size <= 0x8000`, `DCIMVAC` per line, returns the same address. The parser
  `0x10004360` reads the FlatBuffer there. **The element address is a firmware
  VA.**
- `EDGETPU_ALLOCATE_DEVICE_BUFFER` (0x4008ed13) is ENOTTY: no
  `CONFIG_EDGETPU_DEVICE_DRAM`, no implementation. `MAP_DMABUF` (0xc028ed11)
  is wired in `tpu-typesweep.c` (`TSWEEP_DEV=1`) for when a device buffer
  exists.
- Every anonymous page is above 4 GB (`/proc/self/pagemap`), so the window
  cannot name a host page; `TSWEEP_PADDR=1` reports and submits at a physical
  address if one is ever in range.
- The delegate's `word9 = 2` sits in the output half; its run is not evidence
  about the input path.
- **Next:** find the firmware's map for `[0x11000000, 0xFFFFFFFF]`. Candidate:
  the remapped-data pool (TPU 0x10000000, physical `tpu-ctx@91e00000`) may
  extend past `0x11000000`; if so, an allocation there is readable. Otherwise
  the on-device DRAM path has to be implemented in the driver.


## 10. Rev 101: the type moved (U512-U513)

- At in.addr `0x9205c000` the firmware prints `type 255`; every host IOVA
  prints 0. The parse path reads the firmware's own address space.
- A 0x42 marker in the KCI scratch did not appear there: that address is
  mapped memory but not the scratch (the physical base was computed without
  the real `POOL_MEM_OFFSET`).
- Next (R-e): print `shared_mem_paddr`, `POOL_MEM_OFFSET` and the scratch's
  `tpu_addr` from the driver, rebuild only `janeiro`, push, and redo the
  marker test at the exact physical address.



## 11. Rev 103: rev 102 was wrong, and the real next step

- **No setup command has ever been accepted.** rev 102 read acceptance into an
  absent log line. The run behind it (`setup5-20261116.log`) sent `kci_send 0`
  = `KCI_CODE_ACK`, then failed with `typesweep: cannot open the payload`, so
  no element reached the firmware.
- **Every element answers code 9.** `0xf000009`'s low 16 bits are
  `KCI_ERROR_FAILED_PRECONDITION`; words 3+ are padding (`0x100165cd`).
- **The scratch maps `0x1015c000` -> phys `0x9205c000`**, and submitting that
  physical address answers `0xad` (below the firmware's `0x11000000` window):
  address validation happens before any parse.
- **`kci_lowmem` is built and installed but has never run** (no `kci_lowmem`
  line in any log). Order: write the payload to `kci_payload`, then a size to
  `kci_lowmem`; it prints `phys`.
- **`hal-sync.bin` is the right setup payload**: root 20, vtable 10, table 20,
  byte 27 = 5. Submit it at the low page's physical address (`TSWEEP_ADDR`).
- Chroot prep after every reboot: `/proc`, `/dev/dma_heap`, `/dev/janeiro`
  (dynamic major) 0666, `/root/tpu-exec.py`, `/vendor/bin/tpu-typesweep`.


## 12. Rev 104: the low page is real, the setup is dispatched

- `kci_lowmem` works: 0xff at phys `0x82f71000` logs "type 255".
  `TSWEEP_ADDR=<phys> TSWEEP_SIZE=4096` points the element there.
- `hal-sync.bin` at a low page logs **no gate line**: field 1 = 5 passes the
  gate and the firmware dispatches the setup. The response is still code 9 and
  the handler prints none of its lines, so it fails before the scratch checks.
- Next (R-g): read `0x100be104` and the command's field 2 (table at 44, with an
  `0xfff00000`/`0x100000` pair at 52/60) to learn the scratch descriptor;
  `0x12000000`/18 MB is the non-secure region (U468).
- Tool facts: `R` is the chroot path; `run` is uid 1000, so `/dev/janeiro` 0666.
