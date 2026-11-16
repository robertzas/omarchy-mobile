# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-15, rev 91.** Read this first in a new context, then `AGENTS.md` and
`device/cheetah/TPU-PLAN.md` (the plan of record, rev 88). The live status is
`device/cheetah/TPU-STATUS.md` (newest first); the evidence is
`device/cheetah/TPU-HISTORY.md`.

**The goal is not met: no model has run on the TPU and no inference is
claimed.** The transport, the firmware load, the userspace chain and the image
config are all verified. The firmware's one-time setup gate is still closed for
every AP-side command we can produce. Rev 86 adds three measured negatives and
one fact that changes the next experiment.

## 0. What changed in rev 86

1. **The flatbuffer union type does not select the command** (U466): types 1-48
   in the HAL's exact layout, one power-up, all `code 9`. The gate runs before
   the dispatcher.
2. **The element's `+12` does not either** (U467): 0-200, all `code 9`. The
   apparent "153 changed responses" was a tool bug — `struct
   edgetpu_vii_response_element` is `{u64 seq; u16 code; u8 reserved[6]; u64
   retval}`, so word 2's high 16 bits and word 3 are **padding the firmware
   does not clear**. Compare `word2 & 0xffff`, never the whole word. This is
   the same trap rev 83 fell into with `0x14140000`.
3. **The parsed `ImageConfig` is now readable** (U468) at
   `/sys/kernel/debug/edgetpu/janeiro/image_config`, and it shows an **18 MB
   non-secure mapping at TPU `0x12000000` (phys `0x12000000`)** that the plan
   never accounted for. The three secure maps match the setup payload exactly.
   The firmware's global scratch is very likely that NS region, not a secure
   mapping — so the next payload must name `0x12000000`/`0x1200000`.
4. **The firmware log ring is empty this boot** (`head == tail`), and dmesg
   rate-limits duplicate gate lines (10 for 48 commands). dmesg is the only
   usable log oracle, and only for the first few lines after a state change.
5. **Build the module natively.** The cached clang
   (`~/.cache/omamobile/toolchain/clang-r596125/bin/clang-22`) is **x86-64**;
   the arm64 `omamobile-alarm-build` image runs under QEMU and cannot exec it
   (`exec error: no such file or directory`). Use
   `PATH=$CL/bin make ARCH=arm64 LLVM=1 O=$KOUT M=drivers/edgetpu modules`.
   The fresh module lands in the **worktree** at `drivers/edgetpu/janeiro.ko`,
   not in `$KOUT` — installing from `$KOUT` picks up a stale one.

## 0b. What changed in rev 87

1. **`+10` is the request priority, not a type** (U469). The firmware's own log
   says `ERR vii_tracker.h:493 - Invalid priority: 16 for request: 0x11.` for
   every `+10` from 16 to 199, and only 201 answers differently (`code 3`,
   `INVALID_ARGUMENT`, the tracker's check before the gate). Valid priorities
   are 0-15. Do not sweep it again.
2. **Stock's `+12 = 0x35614856` is inert** (U470). Six probes (0, both stock
   words, 1, and code 1 / priority 0 variants), all `code 9`. Reproducing the
   captured stock element's word changes nothing. The header has no type left.
3. **The setup handler is slot 2 of two identical 26-entry tables of Thumb code
   pointers** (U471): bases `0x100e4408` and `0x100e44dc` (linked), handler
   `0x100c16f1` = `0x100c16c0|1`. Neither base occurs as a word and no
   `movw`/`movt` pair builds it, so the constructor is PC-relative. N1c.
4. **The firmware's two address spaces, which the notes kept mixing:** linked at
   `0x10000000` (code, data, vtables — Ghidra's view) and mapped at physical
   `0x93000000`. `file = physical - 0x93000000 + 0x1000`. `0x100xxxxx` is
   linked, `0x93xxxxxx` is physical.
5. **The KCI surface is closed** (U177/U188/U350): code 6 is a power/thermal
   mitigation request answering `14 UNAVAILABLE`, 15/16 are not setup, and the
   captured HAL blob was tried through it. A `kcisend` mode was written this
   round and reverted **unshipped** because this file's own do-not-repeat list
   already covered it — that list earned its keep; keep reading it first.
6. **Verified state:** `tools/pr-check` prints all-ok on the docs and
   `tools/edgetpu-run.c`; the runner still builds and keeps `t10sweep` and
   `magic`. No setup, no model, no inference.

## 0c. What changed in rev 88

1. **The class is named: `LowLevelDriverImpl`.** Every one of the 26 slots in
   both tables resolves its own strings to `low_level_driver_impl.cc`/`.h`, so
   slot 2 (the setup handler) is that class's method — the first time the owner
   of the gate has a name (U472).
2. **Static xref work is finished, not pending.** No table base and none of the
   four setup strings occurs as a 4-byte word; 642 `movw`/599 `movt` sites build
   no pair for either base under any condition code; the only `adr` into the
   page (`0x100e4a94` → `0x100e4b3c`) misses both. GSA relocates the image from
   the 4K header, so another literal/xref scan is wasted work.
3. **Firmware patching is closed.** The header carries a real `BodyHash` at
   0x420, Magic `TPUF` at 0x400, ImageConfig at 0x560 with `privilege_level` 1
   at 0x580. `mobile_firmware_setup_buffer()` authenticates whenever
   `etmdev->gsa_dev` exists, and the unauthenticated NS branch is the `else`, so
   it is unreachable on this phone. Do not spend a boot on it.
4. **`+9` is closed in both directions.** U460 sent code 256 (`+9 = 1`) and got
   the gate; U458 showed a nonzero `+9` is rejected earlier by the
   reserved-field check (`0x14140000`). A `t9sweep` was written this round and
   removed unshipped.
5. **Address corrections.** The setup strings are at linked `0x100eeefc`,
   `0x100ef0ac`, `0x100ef0fc`, `0x100ef138` (older notes were file offsets read
   as VAs, 0x1000 high); the tables holding the handler are
   `0x100e4408`/`0x100e44dc`, not the rev-84 pair.
6. **What is actually left:** N5, the stock oracle, or a field outside the
   48-byte element that the driver does not expose. Every AP-side sweep is
   measured. No setup, no model, no inference.

## 0d. What changed in rev 89

1. **The producer's element is ours.** U220's capture decodes as `seq` 0, code 0
   at `+8`, priority `0x0b` at `+10`, iova `0xffdff000`, size `0x80` — byte for
   byte what `make_elem(elem, 0, 11, …)` sends. The 48-byte header is not the
   discriminator, and no element sweep is worth a boot (U473).
2. **The mapping is proven.** `0x100eedcc` → `vii_handler_layer.cc` at file
   0xefdcc, so `VA = 0x10000000 + file - 0x1000`. The setup-string addresses in
   rev 87/88 were 0x1000 high. Words in `0x100e5xxx..0x100e9xxx` are usually
   interior string pointers (`0x100e8139` → `'sub_grap'`), not code.
3. **The producer is Tachyon, not the AP.** The A17 HAL's `SetupFirmware` and
   the delegate both send the obsolete `RequestAllocation` (U79/U80); the
   firmware refuses it, and KCI 6 with that blob answers `3` (U188). The real
   message comes from the Tachyon core, whose actor needs the vendor `gxp`
   driver. Loading it and starting core 0 still left the gate closed (U225).
4. **So the open work is N6a, offline:** recover the payload schema that
   `0x100c16c0` parses (its scratch list, the size check behind the
   `Global scratch is too small…` line, the completion at `0x100bd614`), then
   build that message and send it with the producer's own element (N6b).
5. **Every easy route is recorded as closed:** element header, payload type,
   KCI 6/15/16, `first_open`, firmware patching, static xrefs, and the GXP-only
   boot. Read `TPU-PLAN.md` §3 and §7 before proposing an experiment.
6. **The handler's entry is `0x100c16f0`,** not `0x100c16c0`: it opens with
   `push.w`/`vpush`, and the vtable's `0x100c16f1` is exactly that address with
   the Thumb bit. `0x100c16c0` is the previous function's tail, so rev 85's
   "interior pointer" was wrong. Readings: `[this+0x3c]` step count,
   `[this+0xd0]` step index, `[this+0x214]+0x150` scratch context, cluster masks
   6/0xf/0x3f from a virtual `+0xc`, validators `0x100bd104`, `0x100c1508`,
   `0x100c15c8`.
7. **An honest limit, not a negative:** the four setup strings print at runtime
   but no word, `movw`/`movt` pair or `adr` builds their address, while the
   handler's own message *is* built by `movw`/`movt`. The mechanism that
   references them is unknown; never write "unreferenced".
8. **Verified:** `tools/pr-check` all-ok; runner builds; no setup, no model, no
   inference.

## 0e. What changed in rev 91

1. **The log's `type %d` is a constant, now proved by experiment.** `codesweep`
   sent element codes 0-24 in one group with the code set in-process; the
   driver's `vii-elem` dump shows all 25 arrived (`+8` 0..24, `+10` 11), all
   answered `code 9`, and the firmware printed `type 0` for every one (U475).
2. **Therefore no field can be found by watching that line.** U76's "the type is
   the element's code" is refuted; every "vary a field, read the printed type"
   sweep is void. The log tells you only gate-or-not.
3. **The element header is closed as a producer in every field** (code, `+9`,
   `+10`, `+12`, `+32..+47`), and the producer's own element is byte-identical
   to ours (U220). Stop looking there.
4. **What remains is the Tachyon/GXP producer** (U79-U81) or the owner-gated
   stock oracle (N5). Nothing AP-side and nothing in the firmware's static image
   is left; see `TPU-PLAN.md` §3, §4b and §7 before proposing anything.

## 1. Current state (2026-11-15 ~19:30)

- Phone on **slot B**, Arch Linux ARM, root over USB SSH; slot marked (U416).
- Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`; the module **on disk
  is the original** (`a51782b0…`), restored after the U468 read. The running
  kernel kept the test module until the next boot; the next boot loads the
  original, so the `image_config` file disappears until the test module is
  installed again.
- Firmware CP3A `edgetpu-janeiro.fw` (1,039,168 B,
  sha256 `7ea9100fc1bd0a6c42f6dd0a5593eeb017fd7b7d629795d9e84aac6c8984ec15`).
- Chroot `/var/lib/omamobile-tpu/chroot`, CP3A HAL 33,448,672 B.
- Payloads in the chroot's `/vendor/etc/`: `hal-sync.bin`, the `setup-hal-t*`
  family, `setup-t1-vec.bin`, and the 48-file `sweep/` directory.
- `omamobile-tpu.service` is active, but as of 2026-11-15 19:27 the boot's power-up
  was spent by the U475 manual client, so `omamobile-tpu --json` shows
  `spent:true` and a zero `fw_info` until the next reboot. That is expected.
- **The modem's NV checksum mismatch (a mark of the 2026-11-14 stock boot) is
  fixed:** a fresh read-only backup into
  `~/omamobile-backups/nv/cheetah-20261115-postg0` (7 partitions, all SAME,
  each copy verified against a second read) supplied the `SHA256SUMS` now
  installed as `/etc/omamobile/modem-nv.sha256`. The modem started and stayed up (ACTIVE=active). The backup is private
  (IMEI): never commit or share it.
- The phone is on the charger at the owner's 50 % limit.
- Offline artifacts: `logs/tpu/handler_asm.txt`, `logs/tpu/fw/…`,
  `logs/tpu/ghidra/`.

## 2. The one-power-up rule (U463, unchanged)

The PSM allows one power-up per boot: the first `/dev/edgetpu` opener powers the
island, a second open wedges it (U381). `omamobile-tpu.service` is the only
loader of `janeiro` (blacklisted in
`vendor/modprobe.d/omamobile-tpu.conf`) and its `tpu-hold` owns that power-up.

- A manual client while the unit is active is the second opener; it hangs.
- Mask the unit and reboot: nothing loads the module. `modprobe janeiro`, then
  wait for `/dev/janeiro` — **its major is dynamic** (501 and 505 seen).
- After the experiment: `systemctl unmask omamobile-tpu; systemctl start
  omamobile-tpu`.
- A hand `mknod` without the module gives a node whose `wakelock` and
  `create_group` return -1; that is not a firmware failure.

## 3. The gate and the setup handler

The gate (`0x100bd9b8`) refuses an ordinary command while `+0x159` is clear and
returns code 9. The handler that sets the flag starts at **`0x100c16c0`**
(bitter: the vtable entry `0x100c16f1` is 0x31 bytes into the body) and sets it
at `0x100c1d12 strb r2, [r3]` after a three-step batch (`+0x158` setup mode,
`+0xd0` step index, `+0x3c` count). No `bl` reaches it: the path is
vtable-only, so the command type is a table index we have not recovered.

The handler's own log lines are the only pass signal, because only it can print
them:

```
Setup is already done, yet received another setup command.        (0x100f00fc)
No global scratches were provided in setup command.               (0x100f0138)
Global scratch is too small to for fallback array allocator, ...  (0x100f00ac)
```

## 4. Next steps, in order

### N1b/N1c: closed (rev 88)

The tables are `0x100e4408` / `0x100e44dc`, 26 entries each of Thumb code
pointers, all belonging to `LowLevelDriverImpl`, with the setup handler at slot
2 (`0x100c16f1` = `0x100c16c0|1`). No static reference to either base exists: no
word in either address view, no `movw`/`movt` pair (642/599 sites decoded), and
the only `adr` into the page misses them. The image is relocated by GSA, so the
dispatcher cannot be found by byte scanning. The gate also has **no `bl`**: the
whole path is virtual dispatch. That is why every earlier scan came back empty,
and it is a closed question — do not re-run it.

Every AP-side element field is now measured: `+8` code 0..24, `+9` (U460, and
nonzero rejected by the reserved-field check), `+10` priority (U469), `+12`
(U470), the union type 1..48 (U466), the payload (U455), the flatbuffer shape
(U464). Firmware patching is blocked by GSA authentication. So the next step is
not another sweep. The producer is the Tachyon core, whose element is identical
to ours and whose payload the firmware refuses; the open work is **N6a**: the
payload schema `0x100c16c0` parses, recovered offline, then sent once (N6b).
**N5** (the stock oracle) stays as the fallback and needs the owner's go.

### N3b (one boot): the scratch vector at `0x12000000`

`tools/tpu-setup-payload.py` should grow a mode that writes one scratch entry
`{0x12000000, 0x1200000}` (the NS mapping U468 found) instead of the three
secure ranges. Send it with the N1b type. Pass: one of the three handler lines.

### N4 (one boot): the setup followed by the HAL's sync

After N2/N3b, run the HAL's `hal-sync.bin` in the same boot; the gate line must
be gone and the response code must be 0.

### N5 (owner-gated): the stock oracle

Capture the first VII command a stock kernel delivers after the image loads:
the element's 48 bytes and the payload. That settles the producer without
inference. It needs a debuggable stock build or a second phone; the 2026-11-14
attempt was a `user` build with no adb root.

## 5. Commands that work

```sh
# state
tools/phone-ssh --fresh 'uname -r; cut -d" " -f1 /proc/uptime; omamobile-tpu --json'
tools/phone-ssh --fresh 'systemctl is-active omamobile-tpu omamobile-modem'

# experiment precondition (U463)
tools/phone-ssh 'systemctl stop omamobile-modem; systemctl stop omamobile-tpu; systemctl mask omamobile-tpu'
tools/phone-ssh 'sync; systemctl reboot'
# after the reboot:
tools/phone-ssh 'modprobe janeiro; i=0; while [ ! -e /dev/janeiro ] && [ $i -lt 40 ]; do sleep 0.5; i=$((i+1)); done; ls -l /dev/janeiro'
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "mountpoint -q $R/dev || mount --bind /dev $R/dev; \
  mountpoint -q $R/proc || mount -t proc proc $R/proc; \
  ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc; \
  ln -sfn janeiro $R/dev/edgetpu; ln -sfn janeiro $R/dev/edgetpu-soc"

# the seq run (one group, one power-up)
tools/phone-ssh 'R=/var/lib/omamobile-tpu/chroot; export R; TPU_TIMEOUT=40 \
  PRELOAD="/system/lib64/libnosid.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so" \
  TPU_UID=0 TPU_GID=0 /root/tpu-exec.py run /vendor/bin/edgetpu-run-seq seq \
  /vendor/etc/hal-sync.bin /vendor/etc/setup-hal-t1.bin'

# build the module (host, NOT the arm64 container)
CL=$HOME/.cache/omamobile/toolchain/clang-r596125
KOUT=$HOME/omamobile-kernel/out-tpu-stable
cd ~/omamobile-kernel/wt-tpu-stable
PATH=$CL/bin:$PATH make ARCH=arm64 LLVM=1 O=$KOUT M=drivers/edgetpu modules
# the fresh module is drivers/edgetpu/janeiro.ko in the worktree, not in $KOUT

# install it, one boot, read, restore
REL=$(tools/phone-ssh 'uname -r')
KO=$(tools/phone-ssh "find /usr/lib/modules/$REL -name 'janeiro.ko' | head -1")
tools/phone-ssh "cp -n $KO /root/janeiro.ko.orig; cat > $KO" < ~/omamobile-kernel/wt-tpu-stable/drivers/edgetpu/janeiro.ko
tools/phone-ssh "depmod -a $REL; systemctl stop omamobile-modem; sync; systemctl reboot"
tools/phone-ssh 'cat /sys/kernel/debug/edgetpu/janeiro/image_config'
tools/phone-ssh "cat /root/janeiro.ko.orig > $KO; depmod -a $REL"
```

Traps: `pkill -f "[e]dgetpu-run"` needs the bracket; `tpu-exec.py` needs `R`
exported and takes the mode word before the files; `SEQ_*`/`TYPE12` do not
reach the target; `grep -q` under `pipefail` SIGPIPEs the writer; `debugfs` is
at `/sys/kernel/debug`.

## 6. Do not repeat

- Element code / `+10` / `+12` / union-type sweeps (U273-277, U464, U466,
  U467); the KCI 6 class sweep; KCI 15/16; `first_open`; the DBA/HAL/Tachyon
  setup producers.
- Reading response padding as a status: `0x14140000` and `0xf000009` are
  `reserved` bytes and stale padding. Use `word2 & 0xffff` and `retval`.
- Probing with an unmapped iova: a firmware Data Abort and reload (U455).
- `mknod` instead of `modprobe`; hardcoding the node's major.
- Building the module in the arm64 container with the x86-64 cached clang;
  installing from `$KOUT` when the fresh module is in the worktree.

## 7. Files

- `device/cheetah/TPU-PLAN.md` (rev 88): state machine, program, runbooks.
- `device/cheetah/TPU-STATUS.md`, `TPU-HISTORY.md`: status and the U-log.
- `device/cheetah/TPU-STOCK-ORACLE.md`: the capture plan.
- `tools/edgetpu-run.c` (`seq`, `e12sweep`, `fwlog_scan_g`),
  `tools/tpu-setup-payload.py`, `tools/tpu-exec.py`.
- `logs/tpu/handler_asm.txt`, `logs/tpu/fw/edgetpu-janeiro.fw`,
  `logs/tpu/ghidra/` (private, gitignored).
