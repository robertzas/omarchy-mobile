# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-15, rev 85.** Read this first in a new context, then `AGENTS.md` and
`device/cheetah/TPU-PLAN.md` (the plan of record, rev 85). The live status is
`device/cheetah/TPU-STATUS.md` (newest first); the evidence is
`device/cheetah/TPU-HISTORY.md`.

**The goal is not met: no model has run on the TPU and no inference is
claimed.** The transport, the firmware load and the userspace chain all work.
The firmware's one-time setup gate is closed for every AP-side command we have
produced. Rev 85 narrows that to exactly one unknown: **the numeric command
type that reaches the firmware's setup handler**, which is dispatched only
through a vtable.

## 0. What changed in rev 85

1. **The setup handler starts at `0x100c16c0`, not `0x100c16f0`.** The vtable
   entry is `0x100c16f1`, 0x31 bytes into the body, which is why Ghidra
   "could not decompile" it. This supersedes rev 84's correction.
2. **The `+0x159` setter exists**: `0x100c1d12 strb r2, [r3]`, `r2 = 1`,
   `r3 = this + 0x159`, at the end of the handler. Rev 84's "no store exists"
   came from scanning instruction *text* for `#0x159`; the address is built by
   `addw r3, r4, #0x159` three instructions earlier. Scan for the `addw`.
3. **The setup is a three-step batch** (`0x100bccd4`): `+0x158` = setup mode,
   `+0xd0` = step index 0..2 (3 = done, reset to 0), `+0x3c` = step count, and
   `+0x159` = setup complete. The object is 0x2f8 bytes (`memset` in the
   constructor `0x100b9c20`).
4. **U464 closed the payload-type hypothesis for good.** Six payloads — the A17
   HAL's genuine type-5 command, our scratch payload in types 0/1/3/5 in the
   HAL's layout, and the rev-83 control — went in **one group and one
   power-up**. All six answered `code 9`, `retval 0`, and the firmware logged
   `type 0` six times. The gate is state, not payload.
5. **The node's major is dynamic** (501 in U464, 505 earlier). Never hardcode
   `/dev/janeiro`'s major; wait for devtmpfs.
6. **The handler's other log lines are the pass signal**: `Setup is already
   done, yet received another setup command.` (`0x100f00fc`), `No global
   scratches were provided in setup command.` (`0x100f0138`), `Global scratch
   is too small to for fallback array allocator, %u bytes needed.`
   (`0x100f00ac`). Seeing any of them means the handler ran.

## 1. Current state (2026-11-15 ~17:40)

- Phone on **slot B**, Arch Linux ARM, root over USB SSH; slot marked
  (`01 06 00 00`, U416). `omamobile-tpu.service` is **active** and holds
  `/dev/edgetpu`; the phone is in its normal state.
- Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, built in
  `~/omamobile-kernel/wt-tpu-stable`, output `out-tpu-stable`.
- Firmware CP3A `edgetpu-janeiro.fw` (1,039,168 B,
  sha256 `7ea9100fc1bd0a6c42f6dd0a5593eeb017fd7b7d629795d9e84aac6c8984ec15`)
  at `/usr/lib/firmware/updates/google/`.
- Chroot `/var/lib/omamobile-tpu/chroot`, CP3A HAL 33,448,672 B.
- Payloads in the chroot's `/vendor/etc/`: `hal-sync.bin`,
  `setup-hal-t0.bin`, `setup-hal-t1.bin`, `setup-hal-t3.bin`,
  `setup-hal-t5.bin`, `setup-t1-vec.bin`.
- Battery at the owner's **50 % charge limit**, on the charger.
- Offline artifacts: `logs/tpu/handler_asm.txt` (the handler's disassembly),
  `logs/tpu/fw/edgetpu-janeiro.fw`, `logs/tpu/ghidra/`.

## 2. The one-power-up rule and the boot unit (U463)

The PSM allows exactly **one** TPU power-up per boot: the first
`/dev/edgetpu` opener powers the island, a second open wedges it (U381).
`omamobile-tpu.service` opens it at boot (`tpu-hold`) and is the only thing
that runs `modprobe janeiro` (the module is blacklisted in
`vendor/modprobe.d/omamobile-tpu.conf`).

- While the unit is active, a manual client is the second opener; it hangs.
- Masking the unit and rebooting leaves **no `/dev/janeiro`**: nothing loaded
  the module. A hand `mknod` gives a node whose open succeeds but whose
  `wakelock` and `create_group` return -1. Not a firmware failure.
- The working sequence is: `systemctl stop` + `mask`, reboot, `modprobe
  janeiro`, wait for `/dev/janeiro`, run the client as the first opener,
  then `unmask` + `start`.

Product note: a boot unit that holds the device open means no userspace TPU
client can ever be the first opener. If the unit is kept it must load the
module, create the links and exit, not hold `/dev/edgetpu`. Record this before
changing the package.

## 3. The gate and the setup handler

The gate (`0x100bd9b8`) refuses an ordinary command while `+0x159` is clear:

```
edgetpu janeiro: ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of type 0.
```

It is the guard *in front of* ordinary commands. The handler at
`0x100c16c0` is what sets `+0x159`, and it is reached only through a vtable —
no `bl` in the image targets it, `0x100bd614`, `0x100bccd4` or `0x100b9c20`.
So the setup is a command with a **type** whose dispatch slot is the handler,
and the type is the one datum we do not have.

What the handler does when it runs (all from the disassembly):

- if `+0x158` (setup mode) and `+0xd0 != 3`: `bl 0x100be104` (the work), then
  `0x100bd45c`, `0x100baa30`, `0x100c15d0`, then `vtable[0xb0](this, 1)`;
- if `+0x3c > 1`: notify `[this+0x1f0]`'s `vtable+0x24` with `r1 = 0x16` and
  the argument `{0x100bccd9, this}`;
- if that returns 0: `+0x159 = 1`.

The completion path (`0x100bd614`) then installs the global scratch list at
`[this+0x214]+0x148`, requiring a virtual `+0xc` call to return 14..16 and
calling a virtual `+0x14` to map it.

## 4. Next steps, in order

### N1b (offline, next): read the dispatcher

The tables that hold `0x100c16f1` are at `0x100e5398` and `0x100e54bc`. The
code that indexes them materialises the base with a literal: scan the image for
4-byte words in `0x100e5300..0x100e5700`, take the addresses of the hits (these
are the `ldr` literal pools), and disassemble the functions that load them.
The dispatcher will load the table, index it by the command type, and bound the
index by a count or compare it against a small constant — **that constant is
the answer**. Cross-check with the gate's caller: `0x100bd9b8` gets the type in
`r1`, so its caller holds the type in a register and is the same function that
indexes the table.

Helper (laptop, no phone):

```sh
python3 - <<'PY'
import capstone, struct
d=open('logs/tpu/fw/edgetpu-janeiro.fw','rb').read(); base=0x10000000
for off in range(0, len(d)-3, 4):
    v=struct.unpack_from('<I',d,off)[0]
    if 0x100e5300 <= v <= 0x100e5700: print(hex(base+off), '->', hex(v))
PY
```

**Pass:** a numeric type. **Stop:** if the table is built at load from a
descriptor, record the descriptor and go to N5.

### N2 (one boot): send that type with the verified scratch payload

Use §5 R2, then `edgetpu-run-seq seq` with `setup-hal-t1.bin` (its three
scratch ranges equal the image's three IOMMU mappings). **Pass:** one of the
three handler lines in §0.6, or no gate line. **Stop:** a Data Abort, a reset,
or the door stopping. **Rollback:** reboot. Then N4: the HAL's sync after the
setup, expecting VII accepted instead of `FAILED_PRECONDITION`.

### N3 (offline build, one boot): the kernel's parsed `ImageConfig`

A read-only debugfs file that prints `privilege_level`, `num_iommu_mapping`
and each `{tpu_addr, size, phys}` the driver parsed, compared with the plan's
§2.3. If the parse is shifted, the scratch install would fail even after the
gate opens. Second in line, not first.

### N5 (owner-gated): the stock oracle

The exact bytes stock's HAL sends first. It needs a debuggable stock build or a
second phone; the 2026-11-14 attempt was a `user` build with no adb root. Do
not ask for slot A without one.

## 5. Commands that work (and the traps)

```sh
# state (safe; KCI door only)
tools/phone-ssh --fresh 'uname -r; cut -d" " -f1 /proc/uptime; omamobile-tpu --json'
tools/phone-ssh --fresh 'cat /sys/class/power_supply/max170xx_battery/capacity'

# stop the modem before a reboot; it ends "failed" by design after ~40 s
tools/phone-ssh 'systemctl stop omamobile-modem'
tools/phone-ssh 'sync; systemctl reboot'

# the experiment precondition (U463)
tools/phone-ssh 'systemctl stop omamobile-tpu; systemctl mask omamobile-tpu'
tools/phone-ssh 'sync; systemctl reboot'
# then: modprobe janeiro, wait for /dev/janeiro (its major is dynamic), then
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "mountpoint -q $R/dev || mount --bind /dev $R/dev; \
  mountpoint -q $R/proc || mount -t proc proc $R/proc; \
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc; \
  ln -sfn janeiro $R/dev/edgetpu; ln -sfn janeiro $R/dev/edgetpu-soc"

# the seq sweep (U464, works)
tools/phone-ssh 'R=/var/lib/omamobile-tpu/chroot; export R; TPU_TIMEOUT=40 \
  PRELOAD="/system/lib64/libnosid.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so" \
  TPU_UID=0 TPU_GID=0 /root/tpu-exec.py run /vendor/bin/edgetpu-run-seq seq \
  /vendor/etc/hal-sync.bin /vendor/etc/setup-hal-t0.bin /vendor/etc/setup-hal-t1.bin \
  /vendor/etc/setup-hal-t3.bin /vendor/etc/setup-hal-t5.bin /vendor/etc/setup-t1-vec.bin'

# restore
tools/phone-ssh 'systemctl unmask omamobile-tpu; systemctl start omamobile-tpu'

# build the runner (laptop, Android clang + the chroot's bionic)
CL=~/.cache/omamobile/toolchain/clang-r596125/bin/clang
C=out/vendor-chroot-edgetpu/root
$CL --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
    -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
    -o out/tpu-client/edgetpu-run-seq tools/edgetpu-run.c \
    -L$C/apex/com.android.runtime/lib64/bionic -L$C/system/lib64 -L$C/vendor/lib64 \
    -llog -lc -lm -ldl -ledgetpu_util -ldarwinn_hal

# payloads
python3 tools/tpu-setup-payload.py --hal-layout --type 1 --out out/tpu/setup-hal-t1.bin
```

Traps: `pkill -f "[e]dgetpu-run"` needs the bracket or it kills the remote
shell; `tpu-exec.py` needs `R` exported and takes the mode word **before** the
files; without it the binary prints `create device status: 13`; `tpu-exec.py`
rebuilds the environment from its own knob list, so `SEQ_*`/`TYPE12` do not
reach the target; `grep -q` under `pipefail` SIGPIPEs the writer (use
`grep -c`); tracefs is `/sys/kernel/tracing`.

## 6. Do not repeat

- Element code / `+10` / `+12` sweeps; the flatbuffer-shape sweep; the
  payload-type class (U464).
- KCI 6 (classes 14/15/16), KCI 15/16, KCI 17-31, the `first_open`
  hypothesis, the DBA/HAL/Tachyon setup producers.
- Reading response `reserved` bytes as a status.
- Decompiling `0x100c16f0` as an entry; scanning for `#0x159` stores instead of
  `addw`.
- Running a manual client with `omamobile-tpu.service` active; `mknod`
  instead of `modprobe`; hardcoding the node's major.

## 7. Files

- `device/cheetah/TPU-PLAN.md` (rev 85): the plan of record, with the state
  machine, the program and the runbooks.
- `device/cheetah/TPU-STATUS.md`: live status, newest first.
- `device/cheetah/TPU-HISTORY.md`: the U-log.
- `device/cheetah/TPU-STOCK-ORACLE.md`: the owner-gated capture.
- `tools/edgetpu-run.c`, `tools/tpu-setup-payload.py`, `tools/tpu-exec.py`,
  `tools/tpu-fwsetup.sh`, `tools/tpu-hal-harness.c`.
- `logs/tpu/handler_asm.txt`, `logs/tpu/fw/edgetpu-janeiro.fw`,
  `logs/tpu/ghidra/` (all private, gitignored).
