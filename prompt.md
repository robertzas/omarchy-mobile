# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-16, rev 95.** Read this first, then `AGENTS.md` and
`device/cheetah/TPU-PLAN.md` (the plan of record, rev 95). Live status:
`device/cheetah/TPU-STATUS.md` (newest first). Evidence:
`device/cheetah/TPU-HISTORY.md` (U-log, newest entries U492-U494).

**The goal is not met: no model has run on the TPU and no inference is
claimed.** The transport, the firmware load, the kernel driver and the
userspace chain are verified. The one-time firmware setup is still closed, but
rev 95 removed the assumption that made it look *unreachable*: the gate's
`type %d` is not a constant, and a real, well-formed stock HAL command parses
into it as `255`. That makes the firmware's own log a usable read-back for
payload-schema work — the first time since U175.

## 0. Do this first: the phone is off the bus

The 2026-11-16 06:31 UTC reboot (for the first `tpu-typesweep` run) answered
SSH at uptime 31 s and then left USB: no `lsusb` gadget, no ping answer, SSH
times out. **Do not send it commands.** Per `AGENTS.md`, ask the human to power
cycle it:

- Power held ~30 s, then Power; or
- Volume Down + Power held ~20 s for fastboot, if it must be fastbooted.

When it answers:

```sh
tools/phone-ssh --fresh 'uname -r; cut -d" " -f1 /proc/uptime; systemctl is-active omamobile-tpu omamobile-modem'
tools/phone-ssh 'systemctl unmask omamobile-tpu; systemctl start omamobile-tpu'
tools/phone-ssh --fresh 'omamobile-tpu --json'
```

Then run the failed experiment from P2 below. The boot from 06:31 has the unit
**masked** and the module not loaded, so if the phone is still on that boot
(not power-cycled) the experiment state is already right — but a phone that
left the bus needs a fresh boot anyway.

## 1. What rev 95 established (and what it overturned)

1. **The gate's `%d` varies.** 1526 `type 0` and 80 `type 255` in `logs/`; the
   255s are the stock CP3A HAL's and the delegate's commands. U475 said "the
   `%d` is a constant" — **refuted**. The stale-ring trap is why it looked
   constant: `ring_type` reads the whole boot's ring, so the chain's earlier
   lines leak into a later process's reading. Read **new bytes only**.
2. **A valid payload reaches the parser.** `/vendor/etc/hal-sync.bin` is a
   clean FlatBuffer: root 20, vtable 10 (len 10, object 18), field 0 at
   table+8 (empty vector), field 1 at table+7 = **union type 5**, field 2 at
   table+12 → union table → one `{0xfff00000, 0x100000}` resource. The
   firmware still answers 255, i.e. it parsed it and did not like the type.
3. **The gate site is decoded**: file `0x457a` (`vii_handler_layer.cc:247`)
   prints `*(u8 *)(r8 + *(u16 *)(obj + 6))`, index 0 short-circuited to 0. So
   the printed type is a **table lookup of a 16-bit field**, not the
   flatbuffer's union byte directly. That 16-bit field is the thing the next
   sweeps have to find.
4. **The consumer is decoded** (`FUN_100bd9b8`): `+0x159` clear → status 9
   (the gate); set → clear it and publish the global scratches at
   `[this+0x214]+0x148`, size class 14..16, when `+0x158` is set and
   `+0xd0 != 3`. `+0x158` = "in setup"; `+0x159` = "scratch publish pending".
   The handler `0x100c16f0` sets `+0x158 = 1` when `+0x159` is clear and sets
   `+0x159` only at `0x100c1d12`.
5. **No version mismatch, no KCI gap**: the CP3A HAL library carries the
   firmware's build number `925724637`, and the A17 vendor `edgetpu-kci.h` is
   the same enum as ours.
6. **The xref method was wrong, not the firmware.** Every `.cc` file-name
   string is pool-referenced (`vii_handler_layer.cc` at `0x100eedcc`, 18
   uses), while the four setup messages are built by `movw/movt`. A linear
   Capstone sweep desyncs in the data; a re-slice from an arbitrary offset
   desyncs the window (U494 produced a memcpy window and a false negative
   that way). Use Ghidra from a function entry, or verify the bytes first.
7. **Address convention**: the plan's numbers are *file offset + 0x10000000*
   (file `0xc16f0` = handler prologue `03 68 5b 69 98 47`). The true link
   address is `0x1000` lower; the body starts after the 4 KiB header.

## 2. The next experiments, in order (each: one boot, one power-up)

### P2: type-byte sweep on the one payload known to parse

```sh
# 1. mask, reboot, hand-load the module (plan R1/R2), create the symlinks BEFORE
#    the first opener
tools/phone-ssh 'systemctl stop omamobile-modem'
tools/phone-ssh 'systemctl stop omamobile-tpu; systemctl mask omamobile-tpu'
tools/phone-ssh 'sync; systemctl reboot'
# after it answers:
tools/phone-ssh 'modprobe janeiro; i=0; while [ ! -e /dev/janeiro ] && [ $i -lt 40 ]; do sleep 0.5; i=$((i+1)); done; ls -l /dev/janeiro'
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "for d in dev proc sys; do mountpoint -q $R/\$d || case \$d in dev) mount --bind /dev $R/dev;; proc) mount -t proc proc $R/proc;; sys) mount --bind /sys $R/sys;; esac; done; ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc; ln -sfn janeiro $R/dev/edgetpu; ln -sfn janeiro $R/dev/edgetpu-soc"

# 2. the tool (already built and staged; rebuild only if the source changes)
#    plan R3 has the exact clang line.
# 3. run it
tools/phone-ssh "R=$R; export R; TPU_TIMEOUT=400 PRELOAD=\"/system/lib64/libnosid.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so\" TPU_UID=0 TPU_GID=0 timeout 300 /root/tpu-exec.py run /vendor/bin/tpu-typesweep /vendor/etc/hal-sync.bin 27 0 255" | tee logs/tpu/typesweep-$(date +%Y%m%d).log
```

**Pass:** any firmware line other than the gate line, or a printed type outside
`{0, 255}`. **Stop:** `TIMEOUT` on every submission (group dead) or a firmware
reload.

### P3: element-field sweep

The lookup index is a u16 at `obj+6`; it may be an element field rather than a
payload byte. `edgetpu-run mapped CODE 0 FILE TYPE12 1` varies the element's
`+8` (code) and `+12`. Sweep `TSWEEP_CODE`/`TSWEEP_PRIO` in
`tools/tpu-typesweep.c` once those knobs are added (they are not yet), or use
the existing `mapped` mode one value at a time (each run needs its own group,
so a boot per value is too expensive: add the knobs first).

### P4: the scratch-naming payload

Rebuild with `--scratch` naming all four regions, including the 18 MB
non-secure one at TPU `0x12000000` (`ImageConfig ns[0]`, U468):

```sh
python3 tools/tpu-setup-payload.py --hal-layout --type N \
  --scratch 0x10000000:0x1000000,0x11000000:0x10000,0x11010000:0x10000,0x12000000:0x1200000 \
  --out out/tpu/setup-tN-ns.bin
```

where N is the type P2/P3 found. **Pass:** one of the handler's three lines
(`Setup is already done…`, `No global scratches…`, `Global scratch is too
small…`). **Stop:** a Data Abort/reload or a "config field we cannot supply"
reply.

### P5 and P6

`+0x159` set means the publish ran: an ordinary VII command should no longer
gate. Then `edgetpu-run` register-graph + invoke and compare against the CPU
reference (`tools/tpu-mini-model.py`, `omamobile-tpu --selftest`). Only then
claim an inference.

### P7 (only if P2-P4 stall): the stock oracle

`TPU-STOCK-ORACLE.md`, owner-gated: a debuggable stock/userdebug build (the
factory image is `user`, no `adb root`), slot A the way back, a fresh NV backup
afterwards because stock rewrites `efs`/`persist`/`modem_userdata`.

## 3. State you must not lose

- Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B **marked**
  successful. Keep resets few.
- Firmware CP3A `edgetpu-janeiro.fw` (1,039,168 B, sha256
  `7ea9100fc1bd0a6c42f6dd0a5593eeb017fd7b7d629795d9e84aac6c8984ec15`).
- Vendor chroot `/var/lib/omamobile-tpu/chroot` (CP3A HAL 33,448,672 B;
  payloads `hal-sync.bin`, `setup-hal-t*`, `setup-t1-vec.bin`, `sweep/`).
- Private artifacts in `logs/tpu/`: `fw/edgetpu-janeiro.fw`, `fw/strings.txt`,
  `handler_asm.txt`, `ghidra/` (scripts + `DumpViiHandler.java`,
  `DumpGate2.java`), `ghidra95.log`, `disasm/`.
- `out/tpu-live/hal-sync.bin` (the 128-byte HAL command, pulled this session).
- `out/tpu-client/tpu-typesweep` (built), `out/vendor-chroot-edgetpu/root`
  (the bionic sysroot the tool builds against).
- The NV backup `~/omamobile-backups/nv/cheetah-20261115-postg0` is private
  (IMEI): never commit, upload or paste it.

## 4. Traps (each has cost a session)

- `ring_type` reads the whole boot's ring: **read new bytes only**. The 255s
  in `gate2`/`e12sweep` are the chain's lines from earlier in that boot.
- Never compare a whole VII response word against a code: use `word2 & 0xffff`.
  `0x14140000` and `0xf000009` are padding/reserved, not statuses.
- An unmapped payload iova is a firmware Data Abort and reload (U455).
- The node's major is dynamic; `mknod` without `modprobe` gives a dead fd.
- Create `/dev/edgetpu` symlinks **before** the first opener (U485).
- Never run a client while `omamobile-tpu.service` is active (U463).
- One power-up per boot; never `rmmod`/`insmod` `janeiro` (U381).
- `pkill -f "[e]dgetpu-run"` needs the bracket; `tpu-exec.py` needs `R`
  exported and takes the mode word before the files; `SEQ_*`/`TYPE12` do not
  reach the target through `tpu-fwsetup.sh`.
- A symlinked private binderfs answers `BINDER_VERSION` EINVAL; bind-mount the
  host's `/dev/binderfs`.
- `grep -q` under `pipefail` SIGPIPEs the writer.
- Build the module natively (not in the arm64 container with the x86-64 cached
  clang): `PATH=$CL/bin make ARCH=arm64 LLVM=1 O=$KOUT M=drivers/edgetpu modules`.
- Ghidra: set `TMode` for the Thumb range and decompile from a **function
  entry**; a linear sweep or an arbitrary re-slice desyncs and manufactures
  false negatives (U472, U494).

## 5. The gate, in one paragraph

Every ordinary VII command is refused with `Setup is not done yet received a
command of type %d` (KCI 9). The status comes from `FUN_100bd9b8`, which
returns 9 while `+0x159` is clear. `+0x159` is set only at `0x100c1d12`, at the
end of the setup handler's path (`0x100c16f0`, vtable slot 2 of the 26-entry
`LowLevelDriverImpl` table), which first sets `+0x158` and runs a three-step
batch (`+0xd0` index, `+0x3c` count, per-step objects at `+0x224`/`+0x228`).
The printed `%d` is `*(u8 *)(r8 + *(u16 *)(obj + 6))`, so the thing to find is
the 16-bit field whose value selects the setup entry — that is what P2/P3
sweep. The handler's own lines are the only unambiguous pass signal:
`Setup is already done, yet received another setup command.`,
`No global scratches were provided in setup command.`, `Global scratch is too
small to for fallback array allocator, %u bytes needed.`

## 6. Routes already closed (do not re-run)

| Route | Closed by | Note |
| --- | --- | --- |
| Tachyon compute session | U486 | vendor core's `InternalCreateClientSession` is a stub returning 12 |
| DBA compiler path | U491 | the runtime's own sync is refused at the same gate; the service wedges |
| A17/A14 HAL, delegate, NN service | U453, U464, U491 | all send the obsolete 128-byte sync |
| GXP map / DCI / KCI / `START_OFFLOAD` | U476, rev 95 #6 | no producer there; KCI enums identical |
| Firmware patching | U472 | GSA authentication + `BodyHash` |
| Element code / `+9` / `+10` / `+12` / union-type sweeps | U458-U475 | they varied fields the gate does not read before dispatch |

## 7. Working rules for the next session

1. **Write the U-record before the next boot.** One experiment, one entry in
   `TPU-HISTORY.md`, one paragraph at the top of `TPU-STATUS.md`, and a plan
   revision only when a load-bearing conclusion changes.
2. **Name the signal before running.** If the signal is not stated, the run is
   a sweep and the plan forbids it.
3. **Owner gates stay** (AGENTS.md §1): slot A, `--set-active`, flashes,
   bootloader/radio/`devinfo`/`persist`/`efs*`/`modem*`/`vbmeta` writes.
   Reboots, slot-B `push`, the firmware path and the private chroot are
   covered by this session's authorization; **announce the screen** and stop
   the modem before a reboot.
4. **Privacy**: MACs, serials, IMEIs, SSIDs, `persist`/`efs` contents and
   Google blobs never go into a commit, a log excerpt or a message.
5. **A phone that stops answering gets no more commands.** Ask for the buttons
   and say plainly what state the experiment was left in.

## 8. Files

- `device/cheetah/TPU-PLAN.md` (rev 95): facts, routes, program, runbooks.
- `device/cheetah/TPU-STATUS.md`, `TPU-HISTORY.md`: status and the U-log.
- `device/cheetah/TPU-STOCK-ORACLE.md`: the owner-gated capture.
- `tools/tpu-typesweep.c` (new): byte sweep with a new-ring-bytes read-back.
- `tools/edgetpu-run.c` (`seq`, `codesweep`, `cmdsweep`, `bytesweep`),
  `tools/tpu-setup-payload.py`, `tools/tpu-exec.py`,
  `tools/tpu-binder-client.c`, `tools/tpu-core-session.c`,
  `tools/tpu-chain-exec.sh`.
- `logs/tpu/ghidra/{DumpViiHandler,DumpGate2}.java` and `logs/tpu/ghidra95.log`.
- `~/omamobile-kernel/wt-tpu-stable`, `out-tpu-stable`, `gxp-stock`,
  `gxp-source-6.1`, `edgetpu-janeiro`.
