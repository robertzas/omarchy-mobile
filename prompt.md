# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-15, rev 94.** Read this first, then `AGENTS.md` and
`device/cheetah/TPU-PLAN.md` (the plan of record, rev 94). The live status is
`device/cheetah/TPU-STATUS.md` (newest first); the evidence is
`device/cheetah/TPU-HISTORY.md`.

**The goal is not met: no model has run on the TPU and no inference is
claimed.** The transport, the firmware load, the kernel driver and the
userspace chain are verified. The firmware's one-time setup gate is still
closed for every AP-side command we can produce. Rev 92 closed four routes and centred the work on the Tachyon compute
session; rev 93 closed that too (U486), and rev 94 closes the DBA compilation
route (U491): the runtime's own setup is refused by the firmware. The only
remaining producer is a stock kernel's first VII element (route B), which is
owner-gated.

## 0. What changed in rev 94 (U491)

1. **The DBA runtime is a setup producer, and its setup is refused.**
   `createSession` makes `libdarwinn_dba_hal_runtime` send the per-cluster
   sync. The firmware answers `Setup is not done yet ... type 0`, the HAL
   logs `error_code=9` and then `Non-ok status from HAL: 13`. Two runs
   reproduced it. This is the same gate 9 as the HAL's and the delegate's.
2. **The session binder parses.** The 80-byte reply is a status header
   (message length 1), then `CreateSessionReturn` {length 72, binder at 12,
   4x int64, bool, int32}. `tools/tpu-dba-client.c` skips the message word
   and reads the binder itself; the V1 client lib is older than the service.
3. **The compile never ran.** `createCompilation` (transaction 3) needs
   `android.hardware.graphics.allocator.IAllocator/default`; without it
   `AHardwareBuffer_allocate` waits forever. Started with
   `/vendor/lib64/hw` on `TPU_LP`, the allocator registers, but the DBA
   service's next `createSession` hangs: the service wedges after repeated
   failed setups. No `ICompilation`, no model, no inference.
4. **This boot is spent.** The chain is up and the DBA service is wedged;
   do not start the unit or open the TPU again. A reboot restores the
   normal state; the next attempt needs a new boot and route B's owner.

## 0a. What changed in rev 92 (U476/U477)

1. **The GXP route is not "missing a driver".** The tree carries a 1,892-line
   `drivers/gxp/gxp.c` bring-up (firmware parse, GSA auth, core 0 start), and
   separately a full **stock-gxp port** (`~/omamobile-kernel/gxp-stock`,
   19.6k lines) that completed `GXP_ALLOCATE_VIRTUAL_DEVICE`,
   `GXP_MAP_TPU_MBX_QUEUE` and the wake (U185, U228). The premise in rev 91
   ("needs the vendor gxp driver and does not run on mainline") is stale.
2. **The stock GXP calls `edgetpu_ext_driver_cmd` only with
   `ALLOCATE_EXTERNAL_MAILBOX` / `FREE_EXTERNAL_MAILBOX`.** It never calls
   `START_OFFLOAD`; `gxp-common-platform.c:686,713,736`. `START_OFFLOAD` and
   `GET_IIF_MANAGER` are unimplemented in our driver and unused by stock —
   not the wall.
3. **`after_map_tpu_mbx_queue` is dead code in the stock tree.** It is
   declared (`gxp-internal.h:268`), called (`gxp-common-platform.c:791`), and
   **never assigned** anywhere. It is NULL in the stock build. Not the wall.
4. **KCI parity.** The vendor `janeiro.ko` exports 21 `edgetpu_kci_*` ops; our
   driver implements the same set. There is no KCI op to port and no missing
   KCI command. This closes the KCI door with a symbol comparison, not another
   sweep.
5. **The tachyon service exposes a C/NDK API and a binder name.**
   `libedgetpu_tachyon.google.so` exports `TachyonComputeService_create`,
   `TachyonComputeService_createSession`,
   `TachyonComputeSessionConfig_create/setPrivileged`,
   `TachyonComputeSession_setupCommandQueue/setupResponseQueue/sendCommand`,
   and `IComputeService::fromBinder`. The service's rc registers
   `com.google.edgetpu.tachyon.IComputeService/default` as user `system`,
   oneshot, disabled, class `hal`. `tools/tpu-binder-client.c` (503 lines)
   already speaks raw binder to it, and `tools/tpu-core-session.c` drives
   `libtachyon_core`'s session constructor directly.
6. **Rev 92's honest limit.** A naive linear Capstone sweep for `bl` targets
   in the firmware fails: the gate address `0x100bd9b8` is a log call site
   inside the gate path and the sweep mis-decodes it among data. Use the
   Ghidra project at `logs/tpu/ghidra/` with entry `0x100c16f0`; do not spend
   another turn on a fresh sweep.

## 1. Current state (2026-11-15 ~20:10)

- Phone on **slot B**, Arch Linux ARM, root over USB SSH; slot marked (U416).
- Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`; the module on disk
  is the original (`a51782b0…`). The next boot loads the original.
- Firmware CP3A `edgetpu-janeiro.fw` (1,039,168 B,
  sha256 `7ea9100fc1bd0a6c42f6dd0a5593eeb017fd7b7d629795d9e84aac6c8984ec15`).
- Chroot `/var/lib/omamobile-tpu/chroot`, CP3A HAL 33,448,672 B. The chain
  script's own root is `/usr/lib/omamobile-vendor/edgetpu/root`; check which
  copy you are using before a run.
- Payloads in the chroot's `/vendor/etc/`: `hal-sync.bin`, the `setup-hal-t*`
  family, `setup-t1-vec.bin`, and the 48-file `sweep/` directory.
- `omamobile-tpu.service` is active, but the boot's power-up was spent by the
  U475 manual client, so `omamobile-tpu --json` shows `spent:true` and a zero
  `fw_info` until the next reboot. Expected.
- **The modem is up.** Its NV checksum mismatch (a mark of the 2026-11-14
  stock boot) was fixed with a fresh read-only backup
  (`~/omamobile-backups/nv/cheetah-20261115-postg0`: 7 partitions, all SAME,
  each chunk verified against a second read) whose `SHA256SUMS` is now
  `/etc/omamobile/modem-nv.sha256`. The backup is private (IMEI): never commit
  or share it.
- `/dev/binderfs` was **absent** on the current boot while one
  `/system/bin/servicemanager` (pid 1518) is running from an earlier chain.
  A2 mounts binderfs fresh; do not assume the old service is usable.
- The phone is on the charger at the owner's 50 % limit.
- **U480-U483 (this run):** the tachyon C API resolves the service
  (`tools/tpu-tachyon-client.c`), root and system UIDs are refused by the HAL
  ("The client is not an app"), and the chain must run in the **system domain**
  (`/dev/binder`, `SYS_LP`) for the app service to be visible. The app service
  is patched twice in the chroot: `nocheck` (getEdgeTpuFd, U453) and `authok`
  (userIsAuthorized, sha `30aa8e31…`, U483). With both, a privileged session
  returns 12 while the TPU queue map is not held; the A4 boot is next. The
  restored `tools/tpu-tachyon-client.c` is 1,536 lines and drives
  createSession plus both queue setups; do not replace it (U480's mistake).

## 2. The one-power-up rule (U463, unchanged)

The PSM allows one power-up per boot: the first `/dev/edgetpu` opener powers
the island, a second open wedges it (U381). `omamobile-tpu.service` is the
only loader of `janeiro` (blacklisted in
`vendor/modprobe.d/omamobile-tpu.conf`) and its `tpu-hold` owns that power-up.

- A manual client while the unit is active is the second opener; it hangs.
- Mask the unit and reboot: nothing loads the module. `modprobe janeiro`, then
  wait for `/dev/janeiro` — **its major is dynamic** (501, 502 and 505 seen).
- After the experiment: `systemctl unmask omamobile-tpu; systemctl start
  omamobile-tpu`.
- A hand `mknod` without the module gives a node whose `wakelock` and
  `create_group` return -1; that is not a firmware failure.

## 3. The gate and the setup handler

The gate refuses an ordinary command while `+0x159` is clear and returns code
9. The handler that sets the flag starts at **`0x100c16f0`** (the vtable entry
`0x100c16f1` is that address with the Thumb bit) and sets it at
`0x100c1d12 strb r2, [r3]` after a three-step batch (`+0x158` setup mode,
`+0xd0` step index, `+0x3c` count). No `bl` reaches it: the path is
vtable-only, so the command type is a table index we have not recovered.

The handler's own log lines are the only pass signal, because only it can
print them:

```
Setup is already done, yet received another setup command.        (0x100ef0fc)
No global scratches were provided in setup command.               (0x100ef138)
Global scratch is too small to for fallback array allocator, ...  (0x100ef0ac)
```

**The `type %d` in the gate line is a constant** (U475: 25 element codes in
one group, all `type 0`). Never sweep a field and read it.

## 4. The routes

### A (closed, U486): the Tachyon compute session

This route is **closed**: the stock service registers and the C API reaches
it, but its `createSession` calls `TachyonCore_CreateClientSession`, which
returns 12 (`UNIMPLEMENTED`) from the `InternalCreateClientSession` stub,
even with the queue map held and the app-service gates patched. The notes
below are the record; do not spend another boot on it. U490 checked the
system-vs-vendor library question: only `/vendor/lib64/libtachyon_core.so`
exists and the service maps it, so the 12 is the vendor core's answer.

### C (closed, U491): the DBA compiler path

`com.google.edgetpu.dba-service` links `libdarwinn_dba_hal_runtime.so`, the
only vendor code that performs the firmware's one-time setup
(`Hal::CreatePredictor`). C1 inventories its `IDevice`/`ICompilation` AIDL;
C2 drives the compile path with `/vendor/etc/model.tflite` on a boot with
the TPU powered and the map held; C3 captures the setup element and runs the
model. U404/U486.


Every piece exists and one step was never taken: create a session and hand it
the TPU's command/response queues, then watch the TPU cmdq for the producer's
element.

```
app/HAL ──fd──> IComputeService/default ──> libtachyon_core ──> /dev/gxp
                                                              (gxp-stock.ko)
                                   Tachyon firmware writes the TPU setup
```

- A2 (no TPU needed): `binderfs` + `servicemanager` + the tachyon service.
  Pass: `IComputeService/default` registered in `/tmp/ts.log`.
- A3: `tools/tpu-tachyon-client.c` (bionic, `libedgetpu_tachyon.google.so`)
  as an **app UID** (10123): root is refused ("The client is not an app"), and
  a privileged session then needs `com.google.edgetpu.IEdgeTpuAppService/default`
  **on the system domain** (`/dev/binder`, `SYS_LP`; U481), whose
  `userIsAuthorized` then wants the framework's `package_native`. U480/U481.
- A4: with the TPU powered, `gxp-stock.ko` loaded and `gxp-tpu-connect`
  holding the map (U228), run A3 and read the cmdq. Pass: an element we did
  not write (record its 48 bytes and payload) or a handler line.
- A5: replay that payload with `edgetpu-run mapped`; pass: no gate line.

Why this is the producer: the library's own API names
`setupCommandQueue`/`setupResponseQueue`; the delegate's
`CreateComputeSession` is the call U234 identified as "the one expected to
send the setup"; the service registers (U230); and the TPU↔GXP map it needs
completed with ret 0 (U228). The app service is not needed for A2/A3, only for
the delegate's own fd hand-out.

### C progress (U487/U488)

The DBA client is `tools/tpu-dba-client.c`: system binder domain
(`TPU_LP="$SYS_LP"`), `AIBinder_Class_define("com.google.edgetpu.dba.IDevice")`
+ `associateClass`, `AIBinder_prepareTransaction`, transaction 1, and a
`SessionConfig` of `[1][20][f0][b0][f1][b1]`. `createSession` returns OK and
the runtime powers the TPU up (KCI 11/2/5, `power-up ok`), but its device is
`detachable 1 wakelock 0`, so it powers down at finalize and the next power-up
is refused (K1). No setup line. R6 takes the power-up with `tpu-hold` first
and then creates the session; the next step is `createCompilation` with a
HardwareBuffer (`FromFile` is unimplemented) and `createRepeatedExecution`.

### C progress (U489)

R6 is stable: the runner's default `tpu-hold` powers the TPU, the DBA service
starts, and both a privileged and a normal `createSession` return OK
(`OPEN_DEVICE` KCI 9/10, no `Powering down`). The compilation client exists
(`tools/tpu-dba-client.c compile`) and its session parse is fixed, but U491
closes the route: the runtime's own setup is refused by the firmware
(`error_code=9`, HAL status 13), and the service wedges after repeated failed
sessions before the compile request can run. No `ICompilation`, no model. The tachyon
library's callback is session-level (no config setter), so it was never the
create-time gate; the vendor service is only the compiler; on stock U263 saw
no `/dev/edgetpu` fd in the vendor or app service.

### B (fallback, owner-gated): the stock oracle

`TPU-STOCK-ORACLE.md`. Capture the first VII element and payload a stock
kernel delivers. Needs a debuggable stock build or a second phone: the
2026-11-14 attempt was a `user` build with no `adb root`. Slot A is the way
back; stock rewrites `efs`/`persist`/`modem_userdata`, so take a fresh
read-only NV backup afterwards.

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

# A2: binder + the tachyon service (no TPU, safe on a live boot)
R=/usr/lib/omamobile-vendor/edgetpu/root
tools/phone-ssh "mountpoint -q /dev/binderfs || mount -t binder binder /dev/binderfs; \
  mountpoint -q $R/dev/binderfs || mount --bind /dev/binderfs $R/dev/binderfs; \
  for n in binder vndbinder; do ln -sfn /dev/binderfs/\$n /dev/\$n; ln -sfn binderfs/\$n $R/dev/\$n; done; \
  chmod 666 /dev/binderfs/binder /dev/binderfs/vndbinder; \
  PRELOAD='/system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so' \
    TPU_UID=0 TPU_GID=0 LOG=/tmp/sm.log /root/tpu-exec.py daemon sm /system/bin/servicemanager /dev/vndbinder; \
  PRELOAD='/system/lib64/libsegvshim.so /system/lib64/libnosid.so /system/lib64/liblazysvc.so /system/lib64/libpermissionshim.so /system/lib64/libabortshim.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so' \
    TPU_UID=1000 TPU_GID=1000 LOG=/tmp/ts.log /root/tpu-exec.py daemon tachyon /vendor/bin/hw/com.google.edgetpu.tachyon-service; \
  sleep 2; grep -a 'IComputeService\|register' /tmp/ts.log"

# A3/A4: the map and the session
tools/phone-ssh 'insmod /root/gxp-stock.ko; /root/gxp-tpu-connect 1 300 &'
tools/phone-ssh '/root/tpu-binder-client /dev/binderfs/vndbinder 1 0'

# build the module (host, NOT the arm64 container)
CL=$HOME/.cache/omamobile/toolchain/clang-r596125
KOUT=$HOME/omamobile-kernel/out-tpu-stable
cd ~/omamobile-kernel/wt-tpu-stable
PATH=$CL/bin:$PATH make ARCH=arm64 LLVM=1 O=$KOUT M=drivers/edgetpu modules
# the fresh module is drivers/edgetpu/janeiro.ko in the worktree, not in $KOUT
```

Traps: `pkill -f "[e]dgetpu-run"` needs the bracket; `tpu-exec.py` needs `R`
exported and takes the mode word before the files; `SEQ_*`/`TYPE12` do not
reach the target; `grep -q` under `pipefail` SIGPIPEs the writer; `debugfs` is
at `/sys/kernel/debug`; a symlinked private binderfs answers
`BINDER_VERSION` EINVAL — bind-mount the host's.

## 6. Do not repeat

- Element code / `+10` / `+12` / `+9` / union-type sweeps (U273-277, U458,
  U460, U464, U466, U467, U469, U470, U475).
- Reading response padding as a status (`0x14140000`, `0xf000009`).
- Probing with an unmapped iova (U455).
- `mknod` instead of `modprobe`; hardcoding the node's major.
- Building the module in the arm64 container with the x86-64 cached clang.
- The GXP-only boot expecting setup (U225, U229); the DCI job/doorbell;
  `START_OFFLOAD`; the KCI op diff (all closed in U476).
- Fresh static xref scans of the firmware; a naive Capstone `bl` sweep.
- Treating the gate's `type %d` as an oracle.

## 7. Files

- `device/cheetah/TPU-PLAN.md` (rev 92): facts, routes, program, runbooks.
- `device/cheetah/TPU-STATUS.md`, `TPU-HISTORY.md`: status and the U-log.
- `device/cheetah/TPU-STOCK-ORACLE.md`: the capture plan.
- `tools/edgetpu-run.c` (`seq`, `codesweep`), `tools/tpu-setup-payload.py`,
  `tools/tpu-exec.py`, `tools/tpu-binder-client.c`,
  `tools/tpu-core-session.c`, `tools/tpu-chain-exec.sh`.
- `logs/tpu/handler_asm.txt`, `logs/tpu/fw/edgetpu-janeiro.fw`,
  `logs/tpu/ghidra/` (private, gitignored).
