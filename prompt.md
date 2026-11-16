# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-16, rev 97.** Read `AGENTS.md`, then
`device/cheetah/TPU-PLAN.md` (the plan of record, rev 97). Live status:
`device/cheetah/TPU-STATUS.md` (newest first). Evidence:
`device/cheetah/TPU-HISTORY.md` (U-log; the newest five entries are this
session's).

**The goal is not met: no model has run on the TPU and no inference is
claimed.** The transport, the firmware load, the kernel driver and the
userspace channel all work. The one-time firmware setup is refused with status
9 for every command, and this session proved *why the obvious attacks cannot
work*: the gate is not a schema problem and not a cache problem.

## 1. What rev 97 established (four boots, hard evidence)

1. **The gate's `%d` is FlatBuffer field 1 of the object the firmware parses.**
   The gate function is `0x10004360`; `r7` is the validator's result,
   `r8 = r7 + *(u32*)r7` the table, `r3 = r8 - *(u32*)r8` the vtable, and the
   printed value is `object[vtable[6]]`. `0x444c` accepts only **5**.
2. **The wire is correct, proven by the driver's own dump:**
   `vii-elem: seq | 0 | 0 | 0 | 0xffffe000 | 0 | 0x80 | 0` and
   `vii-payload 16: … fc000000 …` where `0xfc` is the swept byte. A code sweep
   0..20 carried code 0x12..0x25 in the dump.
3. **Every submission returns `rsp <seq> 0x0 0xf000009 0x100165cd`** — status
   9, the gate — for every code and every payload value.
4. **Three controls were eliminated in this order:** payload byte 27 (0..255),
   cache coherency (`EDGETPU_SYNC_BUFFER` now called, `sync -> 0`), the element
   `code` (clean u32 at `+8`), and the address wrap (dummy mapping first, so
   the payload sits at `0xffffe000`, not `0xfffff000`). None changed the
   answer.
5. **Conclusion: the setup is not driven by the VII queue.** The handler
   (`0x100c16f0`, `LowLevelDriverImpl` vtable slot 2) parses an object no
   userspace producer can fill. It must be called by the firmware's own
   boot/init handoff.
6. **Two tool bugs were silently wasting runs:** `tpu-exec.py` rebuilds the
   child environment from a whitelist (`TSWEEP_*` now added), and the element
   builder wrote "priority" at `+10`, corrupting the u32 `code` at `+8`.
7. **The driver is not missing the image config:** `mobile-firmware.c` is the
   vendor file plus the `adopt_running_fw` test hooks, and it maps the
   firmware header's secure and non-secure IOMMU regions at probe.

## 2. Next steps, in order

### P2': find the caller of the setup handler (offline, laptop)

The handler entry is `0x100c16f0` (`0x100c16f1` with the Thumb bit). The
`LowLevelDriverImpl` vtable has 26 entries; slot 2 points at it. Find the code
that loads `[vtable + 8]` and calls it, and what builds the object it parses
(`[r5+8]`, `[r5+0xc]`). Two outcomes:

- **init/boot handoff:** the setup can only arrive with the image (P3').
- **a KCI event:** send that KCI code with a DMA descriptor to the payload
  (P4').

Useful facts for the RE:

- Address convention: plan address = file offset + `0x10000000` (file `0xc16f0`
  is the handler prologue `03 68 5b 69 98 47`).
- The gate function is `0x10004360`; its validator is `0x100041a8`. A naive
  `ldr pc` switch table in that function points at `0x0ff02fxx` (invalid),
  which makes Ghidra's decompiler fail — read the listing instead.
- BL scan: decoding 4 bytes at every even offset for `bl #<target>` works;
  a full-function sweep does not (data desyncs).
- Scripts: `logs/tpu/ghidra/GateOffline.java`, `CreateFuncs.java`,
  `Decomp2.java`; listings in `logs/tpu/parse_fn_asm.txt`.

**Pass signal:** a call site in the firmware's init path (or a KCI handler)
with the parsed object in hand. **Stop:** any conclusion that needs a firmware
patch (GSA authentication blocks it).

### P3': the bootloader handoff (`adopt_running_fw=1`)

The module already has the parameter. If the bootloader/GSA starts the TPU
image before Linux, that image may already be set up; the driver's normal path
unloads it and starts its own.

```sh
tools/phone-ssh 'systemctl stop omamobile-tpu; systemctl mask omamobile-tpu'
tools/phone-ssh 'systemctl stop omamobile-modem; sync; systemctl reboot'
# after it returns:
tools/phone-ssh 'modprobe janeiro adopt_running_fw=1; dmesg | grep -iE "adopt|GSA state|Powering"'
tools/phone-ssh 'omamobile-tpu --json'
```

**Pass:** `omamobile-tpu --json` reports no `gate_line` bump and a client
command returns status 0. **Stop:** `fw_info` reads zeros after a re-open (the
island powers down on last close).

Caveat: on the 7 Pro the GSA state after a normal boot has been
`GSA_TPU_STATE_RUNNING` only when something loaded the image; check the log
line "adopting the running TPU" from `mobile-pm.c` before concluding.

### P4': the KCI route

Only if P2' names a KCI event. `EDGETPU_IOCTL_KCI_SEND_V` (`_IOW(0xED,34,…)`)
already works for codes 9/11/21; the driver has a `kci_scratch` debugfs
allocation that can serve as the command's DMA descriptor
(`/sys/kernel/debug/…/kci_dma_scratch`, `kci_scratch`). The KCI enum has no
setup code, so this only makes sense with a code found in P2'.

### P5/P6: after the gate opens

`+0x159` set means the publish ran: an ordinary VII command should no longer
gate. Then `edgetpu-run` register-graph + invoke, compared with the CPU
reference (`tools/tpu-mini-model.py`, `omamobile-tpu --selftest`). Only then
claim an inference.

### P7 (owner-gated): the stock oracle

`TPU-STOCK-ORACLE.md`: a debuggable stock/userdebug build (the factory image is
`user`), slot A the way back, a fresh NV backup afterwards because stock
rewrites `efs`/`persist`/`modem_userdata`.

## 3. Hardware rules that still apply

- **One TPU power-up per boot.** The driver logs `Powering down` when the last
  client closes; a second open in the same boot times out its KCI query
  (`-110`). Every client experiment needs its own reboot.
- **Reboot recipe (works, ~15 s to USB):** stop the modem, `sync;
  systemctl reboot`, poll `tools/phone-ssh --fresh` every 5 s.
- **After the reboot:** `modprobe janeiro`, wait for `/dev/janeiro`, create
  `/dev/edgetpu` and `/dev/edgetpu-soc` symlinks (host and chroot) **before**
  the first opener, then run the client.
- **Battery:** the phone charged 11 → 36 % across this session; it is on USB.
  Do not start a power-up below ~15 %.
- **If the phone stops answering:** no more commands; ask for Power ~30 s then
  Power (fastboot: Volume Down + Power ~20 s). This happened once this session
  and the human's power cycle recovered it.

## 4. Tools

| Tool | State |
| --- | --- |
| `tools/tpu-typesweep.c` | payload-byte sweep, element-byte sweep (`TSWEEP_ELEM`), code sweep (`TSWEEP_CODES=1`, `TSWEEP_TYPE`), per-submission sync and response print (`rsp <seq> <w1> <w2> <w3>`). Builds with the R3 clang line; staged at `/var/lib/omamobile-tpu/chroot/vendor/bin/tpu-typesweep`. |
| `tools/tpu-exec.py` | chroot runner; its env whitelist now carries `TSWEEP_*`. The phone copy is `/root/tpu-exec.py` — **re-push it after editing.** |
| `tools/edgetpu-run.c` | `seq`, `codesweep`, `cmdsweep`, `bytesweep`, `mapped`, `payload`, `scratch` modes. |
| `tools/tpu-setup-payload.py` | the A17 HAL's FlatBuffer layout; `--scratch` names the four ranges. |
| `logs/tpu/` | private: firmware, strings, `parse_fn_asm.txt`, Ghidra scripts and logs, every sweep log. |

## 5. Traps (each has cost a session)

- **An env knob you cannot see on the wire is not set.** `tpu-exec.py` drops
  unknown vars; confirm a sweep by reading the `vii-elem` dump in dmesg.
- **The element is 48 bytes: `u64 seq; u32 code; u32 flags; Buffer in; Buffer
  out`,** with `Buffer = {u64 address; u32 size; u32 flags}`. Writing a byte at
  `+10` corrupts the code.
- **The payload must be synced for the device** after any CPU write
  (`EDGETPU_SYNC_BUFFER`, `_IOW(0xED,16,32)`, flags 1).
- **`ring_type` reads the whole boot's ring**: read only the new bytes.
- **Never compare a whole response word against a code**: use `word2 & 0xffff`.
  The observed status word is `0xf000009`.
- **Do not probe with an unmapped iova** (firmware Data Abort + reload).
- **Ghidra:** set TMode, decompile from a function entry, and expect the
  `0x0ff02fxx` switch-table artifact; a linear sweep desyncs.
- **Do not `rmmod`/`insmod` janeiro, do not `mknod`, do not open while
  `omamobile-tpu.service` is active.**

## 6. State files and ownership

- Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B marked.
- Firmware `edgetpu-janeiro.fw`, 1,039,168 B, sha256 `7ea9100f…`.
- Chroot `/var/lib/omamobile-tpu/chroot`: CP3A HAL and payloads.
- `omamobile-tpu.service` is **masked**; the module is hand-loaded only for an
  experiment.
- Private and never commit: the NV backup, `logs/tpu/` firmware and vendor
  blobs, MAC/serials/IMEIs.

## 7. Working rules

1. One experiment, one boot, one U-record in `TPU-HISTORY.md` and one
   paragraph in `TPU-STATUS.md`.
2. Name the pass signal before running; a sweep without one is not allowed.
3. Document every negative — this session's four boots each closed a hypothesis
   and that is why the next route is now narrow.
4. Owner gates (AGENTS.md §1) stay: slot A, `--set-active`, flashes,
   bootloader/radio/`devinfo`/`persist`/`efs*`/`modem*`/`vbmeta` writes.
   Reboots, slot-B `push`, the firmware path and the chroot are covered.
5. Stop the modem before a reboot; announce anything that changes the screen.
