<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-15, rev 84): **the transport and the firmware are up; the
one-time setup gate is still closed, and no model has run. No inference is
claimed.** Rev 83's "the setup is the element's `+12` type" is **refuted by
the U461 log**: the element with `+12=1` still produced the firmware's own
`Setup is not done yet ... type 0` line, and the `0x14140000` rev 83 read as a
status is the response element's six **reserved** bytes — the real `retval`
was 0. The setup payload itself is now confirmed byte-for-byte against the
firmware's `ImageConfig`: its three scratch ranges are exactly the image's
three IOMMU mappings. The A17 HAL's real 128-byte command was decoded from the
driver's own dump, and its union byte sits at table `+7`, not `+8`; the
firmware still printed type 0 for it, so **the gate's `%d` is not the
payload's union type**. The real setup handler entry is `0x100c16f0` (the
Ghidra work used `0x100c16c0`, 0x30 bytes early), it appears in two vtables,
and the only literal-offset store to the setup read is a constructor
(`0x100ba2b8`) that clears it. Rev 78's producer (KCI OPEN_DEVICE) is
refuted. The three open routes are listed in §4; the first is offline.

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B (marked
successful, U416). CP3A firmware `b7dc1f6a…` (1,039,168 B, sha256
`7ea9100f…`), CP3A HAL (33,448,672 B). Battery at the owner's 50 % limit, on
the charger. **This boot's TPU power-up is held by `omamobile-tpu.service`'s
`tpu-hold`**; a manual client is the second opener (see §5 R2).

## 0. How this plan runs

- **One change per boot.** Name the result before the next boot.
- **One TPU power-up per boot.** The first `/dev/edgetpu` opener powers the
  island; a second open wedges the PSM (U381). `omamobile-tpu.service` opens it
  at boot and holds it, so a manual experiment needs the unit masked **and**
  the module loaded by hand (U463, R2). `omamobile-tpu --gate/--json` is
  KCI-only and safe.
- **The firmware's own log is the oracle.** A refused VII command prints
  `Setup is not done yet received a command of type 0`; a real setup step must
  print a *different* line (or none). `mailbox_attached`, a `viiq` group and
  KCI return 0 are transport facts, not setup.
- **Evidence, not narrative.** Every claim names a U-record, a file line or a
  command output. Logs are in `logs/tpu/` (gitignored, private).
- **No blind sweeps.** Element codes, KCI 15/16, the scalar sweeps and the
  flatbuffer-shape sweep are exhausted (U273-U277, U375-U380, U455). A new
  attempt needs a measured string, a caller and a bounded hypothesis.
- **Owner gates.** Slot A, `--set-active`, every flash and every
  bootloader/radio/`devinfo`/`persist`/`efs*`/`modem*`/`vbmeta` write stay
  per-step human gates (AGENTS.md §1). This session's authorization covers
  reboots, slot-B `push`, the firmware path under
  `/usr/lib/firmware/updates/` and the private vendor chroot.
- **Stop the modem before every reboot** (`systemctl stop omamobile-modem`),
  and **announce the screen** before a reboot or a display change.
- **Containment.** Every userspace call is bounded by `timeout`; the chroot's
  `/dev`, `/proc` and `/sys` are bind-mounted and `/dev/edgetpu -> janeiro`.

## 1. Target and the stacks

```
model (TFLite delegate / stock HAL / DBA runtime)
        |  create device, map buffers, register graph, invoke
        v
mainline drivers/edgetpu (janeiro.ko) -- loads the firmware; no setup send
        |  /dev/janeiro (505:0), /dev/edgetpu link
        v
GSA / Trusty loads the A32; firmware edgetpu-janeiro.fw
        v
Janeiro TPU (gs201), one power-up per boot
```

| Stack | What it does now |
| --- | --- |
| CP3A HAL `libdarwinn_hal.so` | creates a group, finalizes, sends the runtime's type-5 sync, gets the gate |
| DBA runtime `libdarwinn_dba_hal_runtime.so` | loads, waits for a client; its `VirtualDevice::Setup` is the same sync |
| TFLite delegate (system binder, `TPU_LP=$SYS_LP`) | gets the fd through the patched app service, sends the same sync, gets the gate |
| Tachyon / GXP | chain up; the cheetah A17 core's `createSession` is a stub (U443) |
| `edgetpu-run` (ours) | the only producer that can send arbitrary elements and payloads |

## 2. Verified facts

### 2.1 Transport (proven)

- The CP3A firmware loads through GSA/Trusty and powers up on our kernel:
  `power-up ok`, `loaded prod firmware (1.0 925724637)`, KCI 11 → 0,
  `fw_info=b7dc1f6a…` (U407).
- `EDGETPU_CREATE_GROUP` (`0x4014ed06`), event registration (`0x4008ed05`) and
  finalize (`0xed08`) return 0; `OPEN_DEVICE ret 0`, `mailbox_attached 1`
  (U404, U408, U428).
- The stock HAL, delegate and DBA run in the chroot; `/dev` must be
  bind-mounted and `/dev/edgetpu` must point at `janeiro`.
- The real OPEN_DEVICE is sent correctly (`mailbox_map 0x2 priv 1 vcid 1
  first 1 state_ret 0`) and does not open the gate (U456).

### 2.2 The gate (proven)

- Every VII command is refused before dispatch with
  `Setup is not done yet received a command of type 0` (KCI 9 /
  `FAILED_PRECONDITION`), for our elements, the HAL's, the delegate's and the
  DBA's.
- The gate reads the payload first: an unmapped payload iova is a firmware
  Data Abort and reload (U455), so an unmapped iova is never a probe.
- The `%d` is **not** the payload's union type: the HAL's own genuine type-5
  command prints 0 (U462), and the element's `+12` word does not change it
  (U461/U460: the `+12=1` element still gated).
- The response's `retval` is 0 for the gate. The `0x14140000` rev 83 read as a
  new status is bytes 12-15 of `struct edgetpu_vii_response_element`, i.e. the
  six `reserved` bytes; `0xf000009` was the low half of a stale/garbage
  padding word, not a status. Do not read padding as a status again.

### 2.3 The setup payload (U462, verified against the firmware)

`tools/tpu-setup-payload.py` writes the A17 HAL builder's layout: root table,
13-slot setup table, field 2 a vector of 16-byte `{addr, size}` scratch
entries, field 3 a vector of 64-byte resources. `out/tpu/setup-t1-vec.bin`
(sha256 `43fd05ec…`) has the length at 156 and the entries at 160.

The three ranges are **exactly** the firmware image's `ImageConfig` mappings.
`mobile-firmware.h` fixes the header at `0x400` and the config at `0x560`,
`CONFIG_TO_SIZE(a) = (1 << (a & 0xFFF)) << 12`:

| TPU address | host phys | config word | size |
| --- | --- | --- | --- |
| `0x10000000` | `0x93000000` | `0x9300000c` | 16 MB |
| `0x11000000` | `0x18290000` | `0x18290004` | 64 KB |
| `0x11010000` | `0x1cc00000` | `0x1cc00004` | 64 KB |

So the payload names the right regions with the right sizes. The builder also
has `--hal-layout`, which puts the union type where the real HAL does (a u8 at
table `+7`, the vector uoffset at `+8`, the union at `+12`).

### 2.4 The HAL's real command (U462)

The driver's payload dump of the A17 HAL's 128-byte type-5 sync decodes as a
valid FlatBuffer:

```
root uoffset 20; vtable 10: size 10, object 18, fields [8, 7, 12]
  field 0 @+8  uoffset 48 -> 76  (empty vector)
  field 1 @+7  u8 = 5           (the union type, in the padding)
  field 2 @+12 uoffset 12 -> 44 (table: one vector of {0xfff00000, 0x100000})
```

This is the schema to copy for any new command, and it shows that a 4-byte
slot layout (`--type-field 1`) puts the type byte at `+8`, where the firmware
looks for the vector. It does not explain the gate (the real command gated
too), but it removes "our flatbuffer is malformed" as a class of hypothesis.

### 2.5 The setup handler (U462, offline)

- The consumer `FUN_100bd9b8` returns 9 while `*(char *)(this + 0x159)` is
  clear; when set it consumes the global scratch list at
  `*(this + 0x214) + 0x148` and accepts a size class of `0xe..0x10` (U455).
- The **real entry is `0x100c16f0`**: its Thumb pointer `0x100c16f1` is in two
  vtables at `0xe5410` and `0xe54e4`, among ~56 handler pointers. Ghidra
  decompiled `0x100c16c0`, which is 0x30 bytes early and does not decompile;
  that is why no caller or table was ever found.
- The only literal-offset store to `+0x158` in the whole image is the
  constructor at `0x100ba2b8`, `strh.w r7, [r4, #0x158]` with `r7 = 0`, next
  to `str.w r7, [r4, #0x15c]`: it **clears** the word. No `movw rX, #0x159`
  or `#0x158` store exists. The setter therefore uses a computed offset or a
  struct copy, and a byte-pattern scan cannot find it.

## 3. Refuted (do not repeat)

- **The element `+12` is the command type (rev 83).** Refuted: the `+12=1`
  element printed the same gate line, and a real type-5 command prints type 0
  (U461/U462). `+12` is a reserved word; 1..200 just changes garbage in the
  response padding.
- **`0x14140000` is a setup error (rev 83).** It is response padding; `retval`
  is 0.
- **KCI 6 is the setup channel.** Zero, 16/4096-byte, descriptor and
  class-14/15/16 payloads answer 14 (`UNAVAILABLE`) (U441, U457).
- **The KCI OPEN_DEVICE sets the setup flag.** It is sent with
  `first_open=1` and accepted; the gate stays (U456).
- **The DBA service or the runtime's `Setup` sends the setup.** Both send the
  same per-cluster sync (U440, U451).
- **The A17 Tachyon core produces it.** `createSession` is a stub (U443).
- **The app-service permission blocks the delegate.** Patched; the delegate
  reaches the firmware and gates (U453).
- **The element `+10` byte, the element code, or the flatbuffer shape selects
  setup.** All swept (U273-U277, U375-U380, U455).
- **`adopt_running_fw` keeps a pre-Linux setup.** GSA reports state 0
  (INACTIVE) at probe; there is nothing to adopt (U236/U237).
- **A KCI code sweep will find it.** KCI 0-14, 15/16, 17-31 measured; only
  25/26/27 are `FAILED_PRECONDITION`, and all are gated consumers (U454).

## 4. Program

| # | Step | Signal that it passed |
| --- | --- | --- |
| N1 | Offline: decompile `0x100c16f0` and the vtables at `0xe5398`/`0xe54bc` | the handler's inputs, and the vtable index that dispatches setup |
| N2 | One boot: `edgetpu-run-seq` with four payloads | a firmware line other than the gate |
| N2a | One boot: the four-payload `seq` sweep on a unit-free boot (U463 preconditions) | each element's response and the firmware line per payload |
| N3 | Offline+one boot: dump the kernel's parsed `ImageConfig` | the three mappings present, with the header's sizes |
| N4 | One boot: the winner from N1/N2, alone | setup accepted; then G1 |
| N5 | Owner-gated stock oracle | the exact setup bytes stock sends |
| G1 | After setup: sync/register a graph | no gate line; VII accepted |
| G2 | First inference | model output matches the CPU reference |
| G3 | Product path | `omamobile-tpu --selftest` exits 0; package ships |

### N1: the handler and its dispatch (offline, next)

1. Ghidra: `DumpSetupHandler.java` already marks Thumb at `0x100c16c0` and
   decompiles; change the entry to **`0x100c16f0`** and the range to
   `0x100c16f0..0x100c1988`.
2. Decompile the functions that read the vtables at `0xe5388`..`0xe5578`; the
   vtable containing `0x100c16f1` is the dispatch object. Its index in the
   table is the command number.
3. Find the `+0x159` setter through the decompiler (a store whose address is
   `this + 0x158/0x159` from a register), not by byte scan.
4. **Pass:** the setup trigger (a KCI/VII code, a boot step, or a field copy)
   and the exact object fields. **Stop:** if the image builds the table at
   load, record the relocation and fall back to N2/N3.

### N2: the four-payload sweep (one boot)

`tools/edgetpu-run.c`'s new `seq` mode sends one element per payload file, in
one group and one power-up, and stays alive so the driver's dump can read the
mappings. Payloads on the phone in `/vendor/etc/`:

| file | what it is | what a change would mean |
| --- | --- | --- |
| `hal-sync.bin` | the A17 HAL's own 128-byte type-5 command | if the gate's `%d` becomes 5, the `%d` is the payload type |
| `setup-hal-t1.bin` | our scratch payload in the HAL's exact layout, type 1 | a different line means the layout, not the type, was wrong |
| `setup-t1-vec.bin` | the rev 83 payload (control) | the gate, as before |
| `setup-hal-t5.bin` | our scratch payload, type 5, HAL layout | the gate, unless 5 is the setup type |

**Pass:** any firmware line other than `Setup is not done yet`. **Stop:** a
reset, a Data Abort, or the door stops answering. **Rollback:** reboot.

### N3: the kernel's `ImageConfig`

Add a read-only debugfs file that prints `privilege_level`,
`num_iommu_mapping` and each `{tpu_addr, size, phys}` the driver parsed, and
compare it with §2.3. If the parse is shifted, the firmware's global scratch
may be unmapped even though its code runs; that would make the gate a symptom
of a bad load, not a missing command. This is one kernel build, no phone
change until the module is replaced and the phone rebooted.

### N4/N5: after N1-N3

N4 runs the single winning step alone. N5 (`TPU-STOCK-ORACLE.md`) stays last:
it needs a debuggable stock build or a second phone, and the 2026-11-14
attempt was a `user` build with no adb root. Do not ask for slot A without
one.

### G1-G3

G1: with setup accepted, the delegate's sync must stop gating; register a
small graph and read `viiq`. G2: a real TPU-compiled model through the
delegate, compared with the CPU reference; only then writes
`/var/lib/omamobile/tpu-setup-proven`. G3: `omamobile-tpu --selftest`, the
package test, `TPU-STATUS.md`/`TPU-HISTORY.md`/`prompt.md`, the package
version and `docs/DEVICES.md`; run `tools/pr-check`; no identifiers or vendor
blobs.

## 5. Runbooks

### R0: read-only baseline

```sh
tools/phone-ssh --fresh 'uname -r; cut -d" " -f1 /proc/uptime; omamobile-tpu --json'
tools/phone-ssh --fresh 'cat /sys/class/power_supply/max170xx_battery/capacity'
tools/phone-ssh --fresh 'systemctl is-active omamobile-tpu omamobile-modem'
```

Stop if the gate is not `ok`, `spent:true`, or the battery is not at the 50 %
limit.

### R1: clean boot (announce it; stop the modem first)

```sh
tools/phone-ssh 'pkill -f "[e]dgetpu-run"; systemctl stop omamobile-modem'
# wait for the unit to end ("failed" by design, ~40 s), then:
tools/phone-ssh 'sync; systemctl reboot'
# after it returns: uptime < 150 s, gate ok, spent:false
```

### R2: the experiment precondition (U463 — read this before any boot test)

`omamobile-tpu.service` is the **only** loader of `janeiro` (the module is
blacklisted in `vendor/modprobe.d/omamobile-tpu.conf`) and its `tpu-hold` owns
the boot's single power-up. A manual client must therefore be the first
opener:

```sh
tools/phone-ssh 'systemctl stop omamobile-tpu; systemctl mask omamobile-tpu'
tools/phone-ssh 'sync; systemctl reboot'
# after the reboot, load the driver by hand and wait for the node:
tools/phone-ssh 'modprobe janeiro; i=0; while [ ! -e /dev/janeiro ] && [ $i -lt 40 ]; do sleep 0.5; i=$((i+1)); done; ls -l /dev/janeiro'
# then the chroot view:
tools/phone-ssh 'R=/var/lib/omamobile-tpu/chroot; mountpoint -q $R/dev || mount --bind /dev $R/dev; ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc; ln -sfn janeiro $R/dev/edgetpu; ln -sfn janeiro $R/dev/edgetpu-soc'
```

After the experiment: `systemctl unmask omamobile-tpu; systemctl start
omamobile-tpu`. A hand `mknod /dev/janeiro c 505 0` without `modprobe` gives a
node with no driver: the open returns a fd, then `wakelock` and
`create_group` return -1 (U463). Do not read that as a firmware failure.

### R3: the `seq` sweep (one boot, R2 done)

```sh
R=/var/lib/omamobile-tpu/chroot; export R   # tpu-exec.py reads R
TPU_TIMEOUT=30 \
PRELOAD="/system/lib64/libnosid.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so" \
TPU_UID=0 TPU_GID=0 \
  /root/tpu-exec.py run /vendor/bin/edgetpu-run-seq seq \
  /vendor/etc/hal-sync.bin /vendor/etc/setup-hal-t1.bin \
  /vendor/etc/setup-t1-vec.bin /vendor/etc/setup-hal-t5.bin
dmesg | grep -aE 'vii-elem|vii-payload iova|Setup is not done|No global|too small|already done' | tail -40
```

`tpu-exec.py` takes the mode word and then the files: `... edgetpu-run-seq seq
FILE...`. Without `seq` the binary falls through to its HAL path, which opens
`/dev/edgetpu` and reports `status: 13` (U463). `tpu-exec.py` also builds a
clean environment and passes only its own knob list, so `SEQ_CODE`,
`SEQ_T10`, `TYPE12` and `SEQ_HOLD` do not reach the target yet; the defaults
(code 1, `+10` 0x0b, `+12` 0, hold 3 s) are what runs. Add them to its list
before relying on them.

### R4: Ghidra (laptop)

```sh
/opt/ghidra/support/analyzeHeadless /tmp/ghidra-tpu proj \
  -import logs/tpu/fw/edgetpu-janeiro.fw -processor ARM:LE:32:v7 \
  -scriptPath logs/tpu/ghidra -postScript DumpSetupHandler.java
```

Set the entry to `0x100c16f0` first (§N1). The raw image is base
`0x10000000`, header 0x1000, vector table at file 0x1000.

### R5: build the runner (laptop)

```sh
CL=~/.cache/omamobile/toolchain/clang-r596125/bin/clang
C=out/vendor-chroot-edgetpu/root
$CL --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
    -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
    -o out/tpu-client/edgetpu-run-seq tools/edgetpu-run.c \
    -L$C/apex/com.android.runtime/lib64/bionic -L$C/system/lib64 -L$C/vendor/lib64 \
    -llog -lc -lm -ldl -ledgetpu_util -ldarwinn_hal
tools/phone-ssh 'cat > /var/lib/omamobile-tpu/chroot/vendor/bin/edgetpu-run-seq' \
  < out/tpu-client/edgetpu-run-seq
```

`-nostdlib` needs the vendor chroot's bionic and the two vendor libs; without
them the link fails on `syscall`, `write`, `dlsym` and `Darwinn*`.

## 6. Decisions and do-not-repeat

- **Do not read a VII response's `reserved` bytes as a status.** Use
  `seq`, `code` and `retval` from `struct edgetpu_vii_response_element`.
- **Do not call `+12` the setup type.** It is reserved; the gate's `%d` is
  firmware state, not the payload's union type.
- **Do not decompile `0x100c16c0`.** The handler entry is `0x100c16f0`.
- **Do not run a manual client while `omamobile-tpu.service` is active.** It
  owns the boot's power-up; mask it, reboot, `modprobe janeiro` (U463).
- **Do not `mknod` the TPU node instead of loading the module.** A node with
  no driver opens but fails the wakelock and the group (U463).
- **Do not pass the payload files without the mode word.** `... seq FILE...`.
- **Do not retry** the element-code sweep, the KCI 6 class sweep, KCI 15/16,
  the `first_open` hypothesis, or the DBA/HAL/Tachyon setup producers.
- **Do not claim G0 passed.** U400 is a partial capture on a `user` build.
- **Do not use `tests/packages` as a TPU signal** (U401 is environmental).
- **50 % charge limit stays; stop the modem before every reboot.**
- **Slot B is marked (U416)**; keep resets few.
- **One power-up, never `rmmod`/`insmod` `janeiro`** (U381/U382): replace the
  module and reboot.
- **Document every negative.** A refuted hypothesis is progress.

## 7. References

- [TPU-STATUS.md](TPU-STATUS.md): the live status, newest first.
- [TPU-HISTORY.md](TPU-HISTORY.md): the full U-log (evidence, not
  instructions).
- [TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md): the owner-gated capture.
- `prompt.md`: the handoff with commands and the current state.
- `tools/edgetpu-run.c` (`mapped`, `seq`), `tools/tpu-setup-payload.py`
  (`--hal-layout`), `tools/tpu-fwsetup.sh`, `tools/tpu-exec.py`.
- `tools/tpu-hal-harness.c`, the in-process DBA harness; `tools/tpu-tachyon-run`,
  `tools/tpu-chain-exec.sh`, the vendor chain.
- `logs/tpu/fw/edgetpu-janeiro.fw` (private), `logs/tpu/ghidra/`.
- `~/omamobile-kernel/wt-tpu-stable`, `out-tpu-stable`: the kernel and builds.
- `/var/lib/omamobile-tpu/chroot`: the CP3A vendor chroot (private).
