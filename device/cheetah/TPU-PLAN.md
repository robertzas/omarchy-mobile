<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-16, rev 97): **the transport, the firmware load, the kernel
driver and the userspace channel work; the one-time firmware setup is closed
to every userspace producer tried so far and no model has run. No inference is
claimed.** Rev 95 refuted the "constant gate type"; rev 96 made the gate a
FlatBuffer field and found the missing cache sync; rev 97 verified the wire
(element, payload bytes, address, code, sync) and measured the firmware's
answer: `0xf000009` (status 9) for **every** command. The gate parses an object
no VII producer can fill, so the setup is not a VII command at all.

Phone state at rev 95: the phone was rebooted for the first typesweep
experiment and **did not come back on USB** (no `lsusb` device, no ping, SSH
timeout). Nothing more can be done remotely until a human power-cycles it
(Power ~30 s, then Power; fastboot by hand is Volume Down + Power ~20 s). All
of rev 95's work below is offline analysis and tooling; no hardware step ran.

## 0. What rev 95 changed (U492-U494)

| # | Finding | Evidence |
| --- | --- | --- |
| 1 | **The gate's `type %d` is not a constant.** It prints `0` for every synthetic payload this bring-up built and **`255`** for the stock CP3A HAL's own command. U475's "the `%d` is a constant" is **refuted**. | `grep -rho "command of type [0-9]*" logs/` → 1526×`0`, 80×`255`; the 255s are the delegate/HAL runs (`chain-delegate{2,3,5}.log`, `gate2`, `e12sweep`) |
| 2 | The stock HAL's command is a **valid FlatBuffer**: `/vendor/etc/hal-sync.bin` 128 B, root 20, vtable 10 (len 10, object 18), fields at table offsets **8** (empty vector), **7** (u8 = **5**, the union type), **12** (union table → one `{0xfff00000, 0x100000}` resource). It parses; the firmware still refuses it. | decoded byte-for-byte from the file, U462's `vii-payload` dump agrees |
| 3 | **The HAL and the firmware are the same build.** `libdarwinn_hal.cp3a.so` carries the firmware's build number `925724637` (4 strings), so the 0-vs-5 parse difference is not a version mismatch. | `strings -a out/tpu-client/libdarwinn_hal.cp3a.so \| grep -c 9257246` = 4 |
| 4 | **Where the `%d` comes from:** the log call site (line 247 of `vii_handler_layer.cc`, format `0x100eeefc`) computes its argument as `*(u8 *)(r8 + *(u16 *)(r3 + 6))` — a **byte from a table indexed by a 16-bit value**, with index 0 short-circuited to type 0. So the printed type is a *lookup* of a u16 the firmware reads at some object's `+6`, not the flatbuffer's union byte directly. | `movw r3,#0xeefc … movs r2,#0xf7 … bl log` with `ldrh r0,[r3,#6]; cbz; ldrb r0,[r8,r0]` immediately before |
| 5 | **The setup consumer decompiled.** `FUN_100bd9b8` locks `+0xd4`; if `+0x159` is clear it returns status **9** (this is the status the caller turns into the gate line); else it clears `+0x159` and, when `+0x158` is set and `+0xd0 != 3`, publishes the global scratch list at `[this+0x214]+0x148` after the size class check `14..16`, then clears. | Ghidra `logs/tpu/ghidra95.log` |
| 6 | **The setup handler's flow re-read from its own code**: reached only through vtable slot 2; it ends by storing 1 to `+0x158` (setup mode) when `+0x159` is clear, and the only `+0x159` setter is `0x100c1d12` further down the same path. So `+0x158` = "setup in progress", `+0x159` = "setup result pending consume", and *nothing the AP sent has ever set either*. | `logs/tpu/handler_asm.txt`, rev 92 §2.4, Ghidra |
| 7 | **The A17 vendor KCI enum is identical to ours** (0-14, 19, 21, 256; 6 skipped, 15-18/20 absent). There is no vendor KCI setup op to port. | `~/omamobile-kernel/edgetpu-janeiro/drivers/edgetpu/edgetpu-kci.h` |
| 8 | **How to xref the firmware correctly.** Every `.cc`/`.h` file-name string in the message area IS referenced from a literal pool (`0x100eedcc "vii_handler_layer.cc"` ×18), while the four setup *message* strings are not; they are built by `movw/movt`. A whole-image Capstone sweep is misaligned by the 4 KiB header (`file = linked - 0x10000000 + 0x1000`) and desyncs in data — the plan's old "no xref exists" is a method error, not a negative. Use Ghidra with a function boundary, or a slice that starts on a verified instruction. | U472 corrected in U494 |

| 9 | **The gate function is a FlatBuffer reader.** Entry `0x10004360`; `r7` is the validator's result, `r8 = r7 + *(u32*)r7` is the table, `r3 = r8 - *(u32*)r8` is the vtable, and the printed type is `object[vtable[6]]` = **field 1**. `0x444c` requires field 1 == **5**. A zero page parses to 0 and an `0xFF` page to 255 — the only two values ever measured. | Capstone from the verified `0x457a`, `logs/tpu/parse_fn_asm.txt` |
| 10 | **No client ever synced the payload for the device.** The map path uses `DMA_ATTR_SKIP_CPU_SYNC`; only `EDGETPU_SYNC_BUFFER` (`_IOW(0xED,16,32)`, flags 1) calls `dma_sync_sg_for_device`. So the TPU read RAM, not the bytes the CPU wrote — zeros for a fresh anon page, `0xFF` for a page the delegate had touched. That is the whole 0-vs-255 story. | `edgetpu-device-group.c:1050`, `:1470`; no sync call in any client |
| 11 | **The wire is verified and every command still returns 9.** The driver's own dump: `vii-elem: seq | 0 | 0 | 0 | addr | 0 | size` and payload byte 27 following the sweep; a code sweep 0..20 (payload field 1 = 5, address moved off the `0xfffff000` wrap to `0xffffe000`) gets `rsp <seq> 0x0 0xf000009 0x100165cd` for all 21 codes and `type 0` for every payload value. | `logs/tpu/rspsweep-20261116.log`, `dmesg` boot +13 s |
| 12 | **Two tool bugs hid the knobs.** `tpu-exec.py` rebuilds the child env from a whitelist, so `TSWEEP_*` never reached the client; the element builder wrote a "priority" byte at `+10`, corrupting the u32 `code` at `+8` to `0x000B00`. Both fixed; the element dump now shows the code following the sweep. | `tools/tpu-exec.py`, `tools/tpu-typesweep.c` |

The one inventory that is new: `tools/tpu-typesweep.c` (now with the sync
call), which sweeps one payload byte and prints the firmware's own new log
lines after each submission — the read-back every earlier sweep lacked.

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B (marked
successful). CP3A firmware `b7dc1f6a…` (1,039,168 B). `omamobile-tpu.service`
is **masked** on the phone until the experiment finishes (`systemctl unmask
omamobile-tpu; systemctl start omamobile-tpu`).

## 1. How this plan runs

- **One change per boot. Name the result before the next boot.**
- **One TPU power-up per boot.** The first `/dev/edgetpu` opener powers the
  island; a second open wedges the PSM (U381). `omamobile-tpu.service` is the
  boot's first opener, so every manual experiment masks it, reboots and
  `modprobe janeiro` (R2).
- **The node's major is dynamic** (501/502/505 seen). Wait for `/dev/janeiro`.
- **Evidence, not narrative.** Every claim names a U-record, a file line or a
  command output. Logs are `logs/tpu/` (gitignored, private).
- **The firmware's own log is the only oracle**, and it must be read *new
  entries only*: the ring is per boot and holds other processes' lines
  (`ring_type` returns the whole boot's last line, which is how 255 was
  misread as stale). `tpu-typesweep` prints only the bytes written since the
  previous submission.
- **Owner gates** (AGENTS.md §1) stay per-step human gates: slot A,
  `--set-active`, flashes, bootloader/radio/`devinfo`/`persist`/`efs*`/
  `modem*`/`vbmeta` writes. This session's authorization covers reboots,
  slot-B `push`, the firmware path under `/usr/lib/firmware/updates/`, the
  private vendor chroot and the experiment binaries.
- **Stop the modem before every reboot**; **announce anything that changes
  the screen**.
- **Containment.** Every userspace call is bounded by `timeout`; the chroot's
  `/dev`, `/proc`, `/sys` are bind-mounted and `/dev/edgetpu -> janeiro`.

## 2. The stack (what exists, what it does)

```
model (TFLite delegate / stock HAL / DBA runtime)
        |  create device, map buffers, register graph, invoke
        v
userspace: app service hands out the TPU fd; the Tachyon service
TachyonComputeSession_setupCommandQueue/setupResponseQueue/sendCommand
        |  IComputeService over vndbinder -> libtachyon_core -> /dev/gxp
        v
kernel: janeiro.ko (our edgetpu)          gxp-stock.ko (stock 6.1 port)
        |  /dev/janeiro, VII/KCI              |  AUR, firmware, core 0,
        |                                     |  ALLOCATE_EXTERNAL_MAILBOX
        v                                     v
TPU firmware edgetpu-janeiro.fw          Tachyon firmware (core 0)
        ^                                     |
        +------ TPU cmdq/rspq at 0xFE100000 ---+
```

| Stack | What it does now |
| --- | --- |
| `drivers/edgetpu` (`janeiro.ko`) | loads the firmware, powers the island, opens device/groups, VII and KCI; **sends no setup** |
| `drivers/gxp` (in-tree) | firmware parse, GSA auth, core 0 start; no mailbox, no TPU interop |
| `gxp-stock.ko` | the vendor 6.1 driver ported to 7.3: full ABI, `ALLOCATE_VIRTUAL_DEVICE`, `MAP_TPU_MBX_QUEUE`, wake locks; core 0 runs (U185, U228) |
| tachyon service | registers `IComputeService/default`; its `createSession` is the vendor core's `InternalCreateClientSession` **stub** returning 12 (U486) |
| CP3A HAL / DBA / delegate | each sends the obsolete 128-byte sync; the firmware refuses all of them at the gate |
| `edgetpu-run` (ours) | the only producer that can send arbitrary elements and payloads |
| `tpu-typesweep` (new, rev 95) | sweeps one payload byte and prints the firmware's new log lines; the schema read-back |

## 3. Verified facts

### 3.1 Transport (unchanged, U404-U464)

- Firmware loads through GSA/Trusty and powers up on our kernel: `power-up ok:
  … GSA state=2`, `loaded prod firmware (1.0 925724637)`, KCI 11 → 0,
  `fw_info=b7dc1f6a…`.
- `EDGETPU_CREATE_GROUP`, event registration and finalize return 0;
  `OPEN_DEVICE ret 0`, `mailbox_attached 1`. The real OPEN_DEVICE is sent
  correctly (`mailbox_map 0x2 priv 1 vcid 1 first 1 state_ret 0`) and does not
  open the gate (U456).

### 3.2 The gate (revised in rev 95)

- Every ordinary VII command is refused with
  `Setup is not done yet received a command of type %d` (KCI 9 /
  `FAILED_PRECONDITION`): ours, the HAL's, the delegate's and the DBA's.
- The `%d` **is FlatBuffer field 1 of the parsed command object** (§0 row 9),
  and the setup path accepts only **5**. But the object it parses is not the
  one userspace writes: with the element, payload, address, code and cache
  sync all verified on the wire (§0 row 11), the answer is still `0xf000009`
  and `type 0`. The gate is a firmware-internal state, not a schema.
- **The setup is not driven by the VII queue.** The handler (`0x100c16f0`,
  `LowLevelDriverImpl` vtable slot 2) must be called by the firmware's own
  boot/init handoff; no userspace command has ever reached it. Finding that
  caller is P2'.
- The status-9 source is `FUN_100bd9b8`: `+0x159` clear → 9. Set → clear it
  and publish the global scratches (`+0x158` set, `+0xd0 != 3`, size class
  14-16). So `+0x159` is a **pending-publish latch**, not a plain done flag.
- The setup handler (vtable slot 2, `0x100c16f0`) sets `+0x158 = 1` when
  `+0x159` is clear, runs a three-step batch (`+0xd0` index, `+0x3c` count,
  per-step objects at `+0x224`/`+0x228`), and sets `+0x159` at `0x100c1d12`.
  Its own pass lines: `Setup is already done, yet received another setup
  command.` (`0x100ef0fc`, line 0x1e3), `No global scratches were provided
  in setup command.` (`0x100ef138`, line 0x1e8), `Global scratch is too small
  to for fallback array allocator, %u bytes needed.` (`0x100ef0ac`, line
  0x220). **These three are the only unambiguous pass signals.**
- The gate reads the payload before dispatch: an unmapped payload iova is a
  firmware Data Abort and reload (U455). Never probe with an unmapped iova.

### 3.3 The setup payload

`tools/tpu-setup-payload.py` writes the A17 HAL builder's layout; the three
secure ranges it names are exactly the firmware `ImageConfig` mappings
(`0x10000000`+16 MB at `0x93000000`, `0x11000000`+64 KB at `0x18290000`,
`0x11010000`+64 KB at `0x1cc00000`). The parsed config also carries one
non-secure mapping, `ns[0]`: 18 MB at TPU `0x12000000`, 1:1 with physical
`0x12000000` (U468) — the likely global-scratch region, and a payload must be
able to name it (the builder needs a `--scratch 0x12000000:0x1200000` run).

### 3.4 The GXP and KCI surface (closed, U476)

`drivers/gxp` has no mailbox/UCI; the stock GXP only allocates and frees the
external mailbox and never calls `START_OFFLOAD`; `after_map_tpu_mbx_queue`
is never assigned; the vendor KCI enum is identical to ours (rev 95 #7). There
is no driver- or KCI-side setup to port.

## 4. Routes

The gate refuses ordinary commands while the firmware has not published its
global scratches. The producer has to make `+0x158`/`+0x159` run, and the
`%d` proves the firmware **parses** at least one real payload. Three readings
remain; the first two are cheap and the third is the oracle.

### R-a (primary): the command type is a parsed field, and the parser is reachable

The `%d` is a table lookup of a u16 at `obj+6`; the stock HAL's valid Command
reads as 255 and ours as 0. Either (a) the table index is a mailbox/command-id
the element must carry, or (b) our payloads and the HAL's are both being
looked up in a table that has no entry for the setup command, and the setup is
a *different* command the firmware accepts before the gate.

Next measurements, in order, each one boot and one power-up:
1. **Byte sweep on a valid base** — `tpu-typesweep /vendor/etc/hal-sync.bin 27`
   (the union type byte) over 0..255. Pass: any new firmware line, or a type
   other than 0/255. This maps the type space on the one payload known to
   parse.
2. **Element-field sweep** — the same tool with the payload fixed, sweeping
   `TSWEEP_CODE`/`TSWEEP_PRIO`/`+12`/`+36`, because the lookup index sits at
   `obj+6` and may be an element field, not a payload field.
3. **Scratch-naming payload** — rebuild with `--scratch 0x10000000:0x1000000,
   0x11000000:0x10000,0x11010000:0x10000,0x12000000:0x1200000` for whichever
   type step 1 finds. Pass: one of the handler's three lines.

Stop: a reset, a Data Abort, or a reply naming a config field we cannot
supply. After a crash the firmware reloads and the boot's power-up is spent.

### R-b (oracle, owner-gated): a stock kernel's first VII element

`TPU-STOCK-ORACLE.md`. Needs a debuggable stock/userdebug build (the stock
factory image is `user` with no `adb root`). Slot A is the way back, and stock
rewrites `efs`/`persist`/`modem_userdata` → a fresh NV backup afterwards.
Capture the first VII element + payload the stock stack delivers after the
image loads. This names the type byte and the element field in one shot.

### R-c (kept only as record): the AP-side producers already driven

| Producer | State |
| --- | --- |
| Tachyon session (route A) | **closed, U486**: the vendor core's `InternalCreateClientSession` is a stub returning 12, map held and app-service gates patched |
| DBA compiler (route C) | **closed, U491**: the runtime's own sync is refused at the same gate; the service wedges after repeated failures |
| A17/A14 HAL, delegate, NN service | each sends the obsolete sync, refused at the gate (U453, U464, U491) |
| GXP map / DCI / KCI / ext-cmd | closed by §3.4 |

## 5. Program

| # | Step | Signal that it passed |
| --- | --- | --- |
| P0 | **Human power-cycles the phone** (it is off the bus) | `lsusb` shows the gadget, `tools/phone-ssh --fresh 'uptime'` answers |
| P1 | Restore the normal state: `systemctl unmask omamobile-tpu; systemctl start omamobile-tpu`; confirm `omamobile-tpu --json` gate `ok` | unit `active`, no `k1_refusals` |
| P2' | **Find the caller of the setup handler** in the firmware: which code loads `[vtable+8]` (slot 2) from the 26-entry table and calls `0x100c16f1`. If it is the firmware's boot/init path, the setup can only come from the image handoff. | a caller whose context is init/boot, not the mailbox |
| P3' | **`adopt_running_fw=1`** (already built): keep a bootloader/GSA image RUNNING and skip the unload, KCI reset and core reset, so any pre-Linux setup survives; then a client command should not gate. | `omamobile-tpu --json` shows no gate line and a client gets status 0 |
| P4' | If P2' shows a **KCI** event (not boot), send it through the KCI queue with a DMA descriptor to the payload (`EDGETPU_IOCTL_KCI_SEND_V` path), not the VII queue. | a KCI reply with code 0 instead of an error |
| P5 | If the handler prints "No global scratches", add them; if it prints "too small", grow them | `+0x159` set: a following ordinary VII command is no longer gated |
| P6 | `edgetpu-run` register-graph + invoke; compare with the CPU reference | a correct model output; `omamobile-tpu --selftest` 0 |
| P7 | Only if P2-P5 stall: route R-b (owner-gated) | the exact setup element and payload |

**Do not** run P2 without P0/P1: the phone is off the bus and the unit is
masked; a new boot with the module hand-loaded and no unit is the state P2
needs, but nothing reaches it until USB is back.

## 6. Runbooks

### R0: read-only baseline

```sh
tools/phone-ssh --fresh 'uname -r; cut -d" " -f1 /proc/uptime; omamobile-tpu --json'
tools/phone-ssh --fresh 'systemctl is-active omamobile-tpu omamobile-modem'
tools/phone-ssh --fresh 'cat /sys/class/power_supply/*/capacity | head -2'
```

Stop if `omamobile-tpu --json` is not `ok` or the battery is not at the 50 %
limit.

### R1: clean reboot (announce it; stop the modem first)

```sh
tools/phone-ssh 'systemctl stop omamobile-modem'     # ~40 s, ends "failed" by design
tools/phone-ssh 'systemctl stop omamobile-tpu; systemctl mask omamobile-tpu'
tools/phone-ssh 'sync; systemctl reboot'
# after it returns: uptime < 150 s, unit inactive, modem active
```

If USB does not return: **stop**. Do not send more commands. Ask the human for
Power ~30 s + Power (or Volume Down + Power ~20 s for fastboot).

### R2: the experiment precondition (U463/U485)

```sh
tools/phone-ssh 'modprobe janeiro; i=0; while [ ! -e /dev/janeiro ] && [ $i -lt 40 ]; do sleep 0.5; i=$((i+1)); done; ls -l /dev/janeiro'
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "for d in dev proc sys; do mountpoint -q $R/\$d || case \$d in dev) mount --bind /dev $R/dev;; proc) mount -t proc proc $R/proc;; sys) mount --bind /sys $R/sys;; esac; done; \
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc; \
  ln -sfn janeiro $R/dev/edgetpu; ln -sfn janeiro $R/dev/edgetpu-soc; chmod 660 /dev/janeiro"
```

Create the `/dev/edgetpu` symlinks **before** the first opener, not as part of
the chain that starts after it.

### R3: build and push the sweep tool (laptop)

```sh
CL=~/.cache/omamobile/toolchain/clang-r596125/bin/clang
C=out/vendor-chroot-edgetpu/root
$CL --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
    -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
    -o out/tpu-client/tpu-typesweep tools/tpu-typesweep.c \
    -L$C/apex/com.android.runtime/lib64/bionic -L$C/system/lib64 -L$C/vendor/lib64 -llog -lc
tools/phone-ssh 'cat > /var/lib/omamobile-tpu/chroot/vendor/bin/tpu-typesweep; chmod 755 /var/lib/omamobile-tpu/chroot/vendor/bin/tpu-typesweep' \
  < out/tpu-client/tpu-typesweep
```

### R4: the typesweep (one boot, one power-up)

```sh
tools/phone-ssh 'R=/var/lib/omamobile-tpu/chroot; export R; \
  TPU_TIMEOUT=400 PRELOAD="/system/lib64/libnosid.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so" \
  TPU_UID=0 TPU_GID=0 timeout 300 /root/tpu-exec.py run /vendor/bin/tpu-typesweep /vendor/etc/hal-sync.bin 27 0 255' \
  | tee logs/tpu/typesweep-$(date +%Y%m%d).log
```

Pass: any new firmware line, or a printed type outside {0, 255}. Stop on
`TIMEOUT` for every submission (the group is dead) or a firmware reload.

### R5: Ghidra (laptop), with the address convention right

```sh
mkdir -p /tmp/ghidra-tpu95
/opt/ghidra/support/analyzeHeadless /tmp/ghidra-tpu95 tpu \
  -import logs/tpu/fw/edgetpu-janeiro.fw -processor ARM:LE:32:v7 \
  -loader BinaryLoader -loader-baseAddr 0x10000000 \
  -scriptPath logs/tpu/ghidra -postScript DumpGate2.java
```

**Address convention, settled in U494 by bytes:** this plan and
`handler_asm.txt` give *file offset + 0x10000000* (file `0xc16f0` is the
`0368 5b69 9847` handler prologue, so its "address" is `0x100c16f0`; the true
link address is `0x1000` lower, the image body starting after the 4 KiB
header). Use the plan's numbers consistently. Raw-binary import puts file
offset 0 at `0x10000000`, which matches them. Set `TMode` for the range and
decompile from a **function entry**, never from a mid-instruction address: a
linear sweep desyncs in the data (and a re-slice from an arbitrary offset
desyncs the whole window, which produced the memcpy window in U494 before the
byte check), and that is how U472's "no xref exists" was manufactured.

## 7. Decisions and do-not-repeat

- **The gate's `%d` is not a constant** (rev 95). Read *new* ring bytes, not
  the boot's last line.
- **Do not compare a whole response word against a code.** Compare
  `word2 & 0xffff`. `0x14140000`/`0xf000009` are response padding/reserved,
  not statuses.
- **Do not read the ring's stale entries as the run's result.** The 255s in
  `gate2`/`e12sweep` were the chain's own lines from earlier in the boot.
- **Do not probe with an unmapped iova** (U455: firmware Data Abort + reload).
- **Do not reclaim `+0x158`/`+0x159` as "setup mode / setup done"** without
  saying which one the code sets: `0x100c1968` writes `+0x158`, `0x100c1d12`
  writes `+0x159`, and `FUN_100bd9b8` *clears* `+0x159` when it consumes.
- **Do not call `0x100c16c0` the handler entry**; it is `0x100c16f0`
  (`0x100c16f1` is the Thumb pointer in the vtable).
- **Do not run a manual client while `omamobile-tpu.service` is active**;
  mask, reboot, `modprobe janeiro`.
- **Do not `mknod` the TPU node**; do not hardcode its major.
- **Do not pass the payload files without the mode word**; `tpu-exec.py` needs
  `R` exported.
- **Do not sweep the VII payload, its field 1, the element code or the element
  bytes again** (U498, U499): all four controls were verified on the wire and
  the firmware still answered 9. The gate is not reachable from the VII queue.
- **Do not trust an env knob without seeing it on the wire.** `tpu-exec.py`
  drops every variable not on its whitelist (`TSWEEP_*` now is), and the
  element's `code` used to be corrupted by a byte at `+10`. Check the
  `vii-elem` dump before believing a sweep.
- **Do not buy another element-code / `+10` / `+12` / `+9` / union-type sweep**
  (U458, U460, U464, U466, U467, U469, U470): they varied fields the gate does
  not read before dispatch. The new sweep varies the payload of a *valid*
  command and reads new log lines.
- **Do not patch the firmware** (GSA authentication and `BodyHash`) and **do
  not re-run static xref scans without a function boundary**.
- **Do not expect the A17 HAL, the DBA or the tachyon core to send the setup**
  (U453, U486, U491).
- **Do not claim a model or an inference until one runs.**
- **50 % charge limit stays; stop the modem before every reboot; slot B is
  marked — keep resets few.**
- **One power-up, never `rmmod`/`insmod` `janeiro`** (U381/U382): replace the
  module and reboot.
- **Document every negative.** A refuted hypothesis is progress.

## 8. References

- [TPU-STATUS.md](TPU-STATUS.md): live status, newest first.
- [TPU-HISTORY.md](TPU-HISTORY.md): the U-log (evidence, not instructions).
- [TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md): the owner-gated capture.
- `prompt.md`: the handoff with commands and the current state.
- `tools/edgetpu-run.c` (`seq`, `codesweep`, `cmdsweep`, `bytesweep`),
  `tools/tpu-typesweep.c` (new), `tools/tpu-setup-payload.py`,
  `tools/tpu-exec.py`, `tools/tpu-binder-client.c`, `tools/tpu-core-session.c`,
  `tools/tpu-chain-exec.sh`.
- `logs/tpu/fw/edgetpu-janeiro.fw`, `logs/tpu/fw/strings.txt`,
  `logs/tpu/handler_asm.txt`, `logs/tpu/ghidra/` (private), `logs/tpu/ghidra95.log`.
- `~/omamobile-kernel/wt-tpu-stable`, `out-tpu-stable`: kernel and builds.
- `~/omamobile-kernel/gxp-stock`, `gxp-source-6.1`, `edgetpu-janeiro`: vendor
  GXP port and the A17 driver source.
- `out/stock-a17/janeiro.ko`, `out/tpu-client/libdarwinn_hal.cp3a.so` (private
  vendor blobs).
- `/var/lib/omamobile-tpu/chroot`: the CP3A vendor chroot (private).
