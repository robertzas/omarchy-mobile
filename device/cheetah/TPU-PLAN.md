<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-15, rev 92): **the transport, the firmware load, the kernel
driver and the userspace chain work; the firmware's one-time setup gate is
closed and no model has run. No inference is claimed.**

Rev 92 is a re-evaluation, not another sweep. It records four measured
negatives about the routes the plan had left open, corrects one stale premise,
and re-centres the program on the only AP-side producer that has never been
driven: **the Tachyon compute session**. The revision history is condensed
here; the record of every revision is in `TPU-HISTORY.md`.

What rev 92 measured (U476, U477):

| Question | Answer | Evidence |
| --- | --- | --- |
| Does the in-tree `drivers/gxp` need the vendor driver? | No: the tree carries a 1,892-line gxp bring-up (firmware load, GSA auth, core 0 start), and a full **stock-gxp port** (`gxp-stock.ko`) that completed the TPU↔GXP mailbox map | `drivers/gxp/gxp.c`; U185, U225, U228 |
| Does the stock GXP call `START_OFFLOAD`? | No. It calls `edgetpu_ext_driver_cmd` only with `ALLOCATE_EXTERNAL_MAILBOX` / `FREE_EXTERNAL_MAILBOX` | `gxp-source-6.1/gxp-common-platform.c:686,713,736` |
| Is the `after_map_tpu_mbx_queue` hook the missing step? | No: it is declared and called but **never assigned** anywhere in the stock tree, so it is NULL in the stock build | `gxp-common-platform.c:791`, `gxp-internal.h:268` |
| Does the vendor driver have a KCI op ours lacks? | No: the 21 `edgetpu_kci_*` ops are identical | `nm out/stock-a17/janeiro.ko` vs `edgetpu-kci.h` |

The one inventory that is new: the Tachyon service and its library expose a
**C/NDK API** (`TachyonComputeService_create/createSession`,
`TachyonComputeSessionConfig_create/setPrivileged`,
`TachyonComputeSession_setupCommandQueue/setupResponseQueue/sendCommand`,
`IComputeService::fromBinder`), the service registers
`com.google.edgetpu.tachyon.IComputeService/default`, and
`tools/tpu-binder-client.c` already speaks to it over raw binder. That is
route A: §4, §5 A2-A5.

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B (marked
successful, U416). CP3A firmware `b7dc1f6a…` (1,039,168 B). On the charger at
the owner's 50 % limit. `omamobile-tpu.service` is active; a manual client must
mask it and reboot (§6 R2).

## 0. How this plan runs

- **One change per boot.** Name the result before the next boot.
- **One TPU power-up per boot.** The first `/dev/edgetpu` opener powers the
  island; a second open wedges the PSM (U381). The boot unit is the first
  opener, so a manual experiment masks it, reboots and `modprobe janeiro`
  (§6 R2).
- **The node's major is dynamic** (501, 502, 505 seen). Never hardcode it;
  wait for `/dev/janeiro` from devtmpfs.
- **The firmware log is gate-or-not, not a field oracle.** It prints
  `Setup is not done yet received a command of type 0` for every ordinary
  command; the `%d` is a constant (U475). Only the handler's three own lines
  mean the setup was reached (§2.4). Do not sweep a field and read `type`.
- **Evidence, not narrative.** Every claim names a U-record, a file line or a
  command output. Logs are in `logs/tpu/` (gitignored, private).
- **No blind sweeps.** The element header, the payload type, the union type,
  KCI 6/15/16, the scalar sweeps and the flatbuffer-shape sweep are exhausted
  (§3). A new attempt needs a measured caller, a schema or a captured message.
- **Owner gates.** Slot A, `--set-active`, every flash, and every
  bootloader/radio/`devinfo`/`persist`/`efs*`/`modem*`/`vbmeta` write stay
  per-step human gates (AGENTS.md §1). This session's authorization covers
  reboots, slot-B `push`, the firmware path under
  `/usr/lib/firmware/updates/` and the private vendor chroot.
- **Stop the modem before every reboot**, and **announce the screen** before a
  reboot or a display change.
- **Containment.** Every userspace call is bounded by `timeout`; the chroot's
  `/dev`, `/proc` and `/sys` are bind-mounted and `/dev/edgetpu -> janeiro`.

## 1. The stack

```
model (TFLite delegate / stock HAL / DBA runtime)
        |  create device, map buffers, register graph, invoke
        v
userspace: the app service hands out the TPU fd; the Tachyon service
TachyonComputeSession_setupCommandQueue/setupResponseQueue/sendCommand
        |  IComputeService over vndbinder -> libtachyon_core -> /dev/gxp
        v
kernel: janeiro.ko (our edgetpu)          gxp-stock.ko (stock 6.1 port)
        |  /dev/janeiro, VII/KCI              |  AUR, firmware, core 0,
        |                                     |  ALLOCATE_EXTERNAL_MAILBOX
        v                                     v
TPU firmware edgetpu-janeiro.fw          Tachyon firmware (core 0)
        ^                                     |
        +------ TPU cmdq/rspq at 0xFE100000 ---+  the producer the gate waits for?
```

| Stack | What it does now |
| --- | --- |
| `drivers/edgetpu` (`janeiro.ko`) | loads the firmware, powers the island, opens device/groups, VII and KCI; **sends no setup** (it has no such call) |
| `drivers/gxp` (in-tree) | our bring-up: parses the firmware, authenticates via GSA, starts core 0; **no mailbox, no TPU interop** |
| `gxp-stock.ko` | the vendor 6.1 gxp driver ported to 7.3 (`~/omamobile-kernel/gxp-stock`): full ABI, `GXP_ALLOCATE_VIRTUAL_DEVICE`, `GXP_MAP_TPU_MBX_QUEUE`, wake locks; core 0 runs (U185, U228) |
| tachyon service | `com.google.edgetpu.tachyon-service`, `IComputeService/default`, user `system`, oneshot, disabled by default; registers once binderfs exists (U230) |
| CP3A HAL / DBA / delegate | run in the chroot; each sends the obsolete pre-Tachyon 128-byte `RequestAllocation` and is refused |
| `edgetpu-run` (ours) | the only producer that can send arbitrary elements and payloads (`seq`, `codesweep`) |

## 2. Verified facts

### 2.1 Transport

- The CP3A firmware loads through GSA/Trusty and powers up on our kernel:
  `power-up ok: … GSA state=2`, `loaded prod firmware (1.0 925724637)`,
  KCI 11 → 0, `fw_info=b7dc1f6a…` (U407, U464).
- `EDGETPU_CREATE_GROUP` (`0x4014ed06`), event registration (`0x4008ed05`)
  and finalize (`0xed08`) return 0; `OPEN_DEVICE ret 0`,
  `mailbox_attached 1` (U404, U408, U428).
- The real OPEN_DEVICE is sent correctly (`mailbox_map 0x2 priv 1 vcid 1
  first 1 state_ret 0`) and does not open the gate (U456).

### 2.2 The gate

- Every ordinary VII command is refused before dispatch with
  `Setup is not done yet received a command of type 0` (KCI 9 /
  `FAILED_PRECONDITION`): ours, the HAL's, the delegate's and the DBA's.
- The gate reads the payload first: an unmapped payload iova is a firmware
  Data Abort and reload (U455), so an unmapped iova is never a probe.
- The `%d` is **a constant**, not a field: U475 sent element codes 0-24 in one
  group with the code set in-process, the driver's `vii-elem` dump proved all
  25 arrived (`+8` = 0..24, `+10` = 11), and the firmware logged `type 0` for
  every one. U466 (union type 1-48), U467 (`+12` 0-200), U469 (`+10` is the
  priority, valid 0-15) and U470 (stock's `+12` is inert) close the rest.
- The response's `retval` is 0 for the gate. `0x14140000` is bytes 12-15 of
  `struct edgetpu_vii_response_element`, i.e. the six `reserved` bytes;
  `0xf000009` was a stale padding word. Never read padding as a status.

### 2.3 The setup payload

`tools/tpu-setup-payload.py` writes the A17 HAL builder's layout: root table,
13-slot setup table, field 2 a vector of 16-byte `{addr, size}` scratch
entries, field 3 a vector of 64-byte resources. `out/tpu/setup-t1-vec.bin`
(sha256 `43fd05ec…`) has the length at 156 and the entries at 160. The three
ranges are exactly the firmware image's `ImageConfig` mappings
(`mobile-firmware.h`: header `0x400`, config `0x560`,
`CONFIG_TO_SIZE(a) = (1 << (a & 0xFFF)) << 12`):

| TPU address | host phys | config word | size |
| --- | --- | --- | --- |
| `0x10000000` | `0x93000000` | `0x9300000c` | 16 MB |
| `0x11000000` | `0x18290000` | `0x18290004` | 64 KB |
| `0x11010000` | `0x1cc00000` | `0x1cc00004` | 64 KB |

`--hal-layout` puts the union type where the real HAL does (a u8 at table
`+7`, the vector uoffset at `+8`, the union at `+12`); the HAL's own 128-byte
command decodes as root 20, vtable 10, fields `[8, 7, 12]` (U462).

### 2.4 The setup handler and its state machine (U465, offline)

All addresses are the firmware's link addresses (image base `0x10000000`,
header `0x1000`).

| Address | What it is |
| --- | --- |
| `0x100c16f0` | **the setup handler's entry** (`push.w {r4-r8,sb,sl,fp,lr}` then `vpush {d8}`; the vtable's `0x100c16f1` is this address with the Thumb bit) |
| `0x100c1d12` | **the only setter**: `strb r2, [r3]` with `r2 = 1`, `r3 = this + 0x159` |
| `0x100c1c8a` | if `+0x158` (setup mode): production check, then `bl 0x100be104` (the work), `0x100bd45c`, `0x100baa30`, `0x100c15d0`, then `vtable[0xb0](this, 1)` |
| `0x100c1ce2` | if `+0x3c > 1`: notify `[this+0x1f0]` `vtable+0x24` with `r1 = 0x16`, arg `{0x100bccd9, this}`; if it returns 0, set `+0x159` |
| `0x100bd9b8` | the log call inside the gate path: `log(-1, file, 0x51e, "Setup is not done yet … type %d")` and return 9. It is a call site, not a function entry (rev 92) |
| `0x100bd614` | the setup completion: `+0x158 = 0`; if `+0xd0 == 3` → `+0xd0 = 0` and return; if `+0x159` → the scratch path (list at `[this+0x214]+0x148`, a virtual `+0xc` must return 14..16, then a virtual `+0x14` maps it) |
| `0x100bccd4` | the three-step executor: lock `this+0xd4`; if `+0x158 != 0` and `+0xd0 != 3` → `vtable+0xc0`, then `0x100bbd88`, `0x100bc268`, `0x100bc304`, each `(this, +0xd0)` |
| `0x100b9c20` | the object's constructor: `memset(this, 0, 0x2f8)` |

Readings, all from the disassembly:

- `+0x158` is **setup mode**, `+0xd0` is the **step index** (0..2; 3 means done
  and is reset to 0), `+0x3c` is the **step count**, and `+0x159` is **setup
  complete**. The object is 0x2f8 bytes.
- The pass lines (the only ones only the handler can print): `Setup is already
  done, yet received another setup command.` (`0x100ef0fc`), `No global
  scratches were provided in setup command.` (`0x100ef138`), `Global scratch
  is too small to for fallback array allocator, %u bytes needed.`
  (`0x100ef0ac`).
- The handler compares three vtable slots against fixed addresses
  (`0x100b882d`, `0x100b883d`, `0x100b884d`) and skips the call when they are
  equal: the ordinary optional-hook idiom, not a test double.
- No `bl` in the image targets `0x100c16f0`, `0x100bd614`, `0x100bccd4` or
  `0x100b9c20`: the path is reached through vtables only. The command type is
  delivered by a table index, and the index has to be found in the dispatcher
  (§5 B1), not guessed.
- **Rev 92 limit, stated so it is not repeated:** a naive linear Capstone sweep
  from the image base finds no `bl` to these addresses and mis-decodes the
  gate's call site. The image is a mix of Thumb code and data; use the Ghidra
  project in `logs/tpu/ghidra/` (entry `0x100c16f0`), not a fresh sweep.

### 2.5 The kernel's parsed `ImageConfig` (U468)

`/sys/kernel/debug/edgetpu/janeiro/image_config` prints what the driver parsed:

```
version=1 privilege=1 mappings=3 ns_mappings=1
carveout=0x93000000 firmware=0x93000000 size=0xfd000
remap=0x93200000..0xe00000
map[0] virt=0x10000000 phys=0x93000000 size=0x1000000
map[1] virt=0x11000000 phys=0x18290000 size=0x10000
map[2] virt=0x11010000 phys=0x1cc00000 size=0x10000
ns[0] cfg=0x12000012 addr=0x12000000 size=0x1200000
```

The three secure maps match §2.3, so the payload's scratch vector names real
mappings. `privilege_level` is 1 (TZ). The new fact is `ns[0]`: one 18 MB
non-secure mapping at TPU `0x12000000`, 1:1 with physical `0x12000000`. The
next payload must name it (`tools/tpu-setup-payload.py` needs a mode for it),
because the firmware's global scratch is likely that region.

### 2.6 The GXP and KCI surface (rev 92, measured)

- `drivers/gxp/gxp.c` is a 1,892-line bring-up: AUR/CMU/SSMT map, firmware
  parse and GSA authentication, core 0 PSM and start, debugfs. It has **no
  mailbox, no UCI command and no TPU interop** (grep: no `ext_driver`,
  `offload`, `tpu_mbx` or `mbx_paddr`).
- The stock GXP port is a separate module, `~/omamobile-kernel/gxp-stock`,
  33 files / 19.6k lines from the A17 source (`gxp-source-6.1`), built against
  this kernel with the mechanical 6.1→7.3 fixes (U185). It is the driver that
  made `allocate_vd`, `map_tpu_mbx_queue` and the wake succeed (U228).
- `gxp-common-platform.c:653-800`: the interop is **only** a mailbox
  allocation and an IOMMU map. No `START_OFFLOAD` call exists; no
  `after_map_tpu_mbx_queue` implementation exists.
- `tpu-ext.h`: our `edgetpu_ext_driver_cmd` implements
  `ALLOCATE_EXTERNAL_MAILBOX` and `FREE_EXTERNAL_MAILBOX`;
  `START_OFFLOAD`/`GET_IIF_MANAGER` are unimplemented, and the stock GXP never
  asks for them.
- KCI parity: the vendor `janeiro.ko` exports 21 `edgetpu_kci_*` ops and our
  driver implements the same set (open/close device, join/leave group,
  fw_info, map log/trace buffer, throttling, bus-speed control, tracing
  level, usage, rkci ack, shutdown). There is no KCI op to port.

## 3. Refuted (do not repeat)

- **A field selects the setup, and the log's `type %d` reports it.** U475:
  25 codes, one group, all `type 0`. U466 (union type 1-48), U467 (`+12`
  0-200), U469 (`+10` priority), U470 (stock `+12`), U460/U458 (`+9`) close
  every header field. The log is gate-or-not.
- **The producer is unreachable because mainline has no gxp driver.** Wrong
  (rev 92): there are two, and core 0 runs. The GXP map is transport and is
  done (U228); the missing thing is a Tachyon session command, not a driver.
- **`START_OFFLOAD` is the missing interop call.** The stock GXP never calls
  it; it allocates and frees the external mailbox only (§2.6).
- **The `after_map_tpu_mbx_queue` hook is the missing step.** It is never
  assigned in the stock tree; it is NULL in the stock build.
- **The vendor driver has a KCI op ours lacks.** The 21 ops match.
- **The GXP DCI job/doorbell is a user interface.** DCI is kernel-internal and
  has no ioctl; the user interface is `GXP_MAILBOX_COMMAND` (withdrawn
  2026-11-13).
- **The element `+12` is the command type.** U461/U462/U464/U467: no.
- **The flatbuffer union type selects the command.** U466: no.
- **`0x14140000` is a setup error.** It is response padding; `retval` is 0.
- **KCI 6 is the setup channel.** Zero, 16/4096-byte, descriptor and
  class-14/15/16 payloads answer 14 (`UNAVAILABLE`) (U441, U457).
- **The KCI OPEN_DEVICE sets the setup flag.** `first_open=1` accepted; the
  gate stays (U456).
- **The DBA service or the runtime's `Setup` sends the setup.** Both send the
  same per-cluster sync (U440, U451); the firmware refuses the DBA's too
  (`error_code=9`, `Setup is not done yet`, HAL status 13) (U491).
- **A DBA compile can run without the graphics allocator.** `AHardwareBuffer_allocate`
  waits forever without `android.hardware.graphics.allocator.IAllocator/default`,
  and the service wedges after repeated failed sessions (U491).
- **The A17 Tachyon core's `createSession` produces it.** It is a stub (U443);
  the *service* behind it is a different path (route A).
- **The app-service permission blocks the delegate.** Patched; the delegate
  reaches the firmware and gates (U453).
- **`adopt_running_fw` keeps a pre-Linux setup.** GSA reports state 0 at probe
  (U236/U237).
- **Patching the firmware to open the gate.** `mobile_firmware_setup_buffer()`
  authenticates whenever `gsa_dev` exists (`mobile-firmware.c:421`), and the
  header's `BodyHash`/`sig` would reject an edited body. Closed.
- **Static xref scans of the firmware.** No table base or setup string occurs
  as a 4-byte word, no `movw`/`movt` pair builds one, and GSA relocates the
  image. U471/U472 closed it.
- **The handler starts at `0x100c16c0`.** It starts at `0x100c16f0`; the
  vtable entry `0x100c16f1` is that address with the Thumb bit.
- **A linear Capstone sweep can find the callers.** Rev 92 tried: the gate
  address is a `bl` target *inside* the gate path and the sweep mis-decodes it
  among data. Use Ghidra.
- **The four setup strings are unreferenced.** They print at runtime; the
  referencing mechanism is unknown, and the search is incomplete, not negative.

## 4. The routes

The gate refuses ordinary commands while `+0x159` is 0. The state is created
by the Tachyon firmware, not by any AP driver call we have (§2.6). Two routes
remain; A is primary because it is unexercised and cheap, B is the oracle.

### A (primary): drive the Tachyon compute session

The chain stock uses, and we have every piece of:

```
app service ──fd──> Tachyon service ──libtachyon_core──> /dev/gxp
                                                     (gxp-stock.ko)
                                                          |
                                            Tachyon firmware writes the
                                            TPU setup into the mapped cmdq
```

Evidence it is the producer path: `libedgetpu_tachyon.google.so` exports
`TachyonComputeService_createSession`, `TachyonComputeSession_setupCommandQueue`
and `setupResponseQueue`; the delegate's own call is
`android::edgetpu::tachyon::CreateComputeSession` (U234); the service
registers once binderfs exists (U230); and the TPU↔GXP map it needs completed
with ret 0 (U228). What was never done: create a session and hand it the TPU
queues, then watch the cmdq for the producer's element and payload.

Pass: a VII element appears in the TPU cmdq that our client did not write
(record its 48 bytes and payload), or the firmware prints one of the three
handler lines. Stop: a reset, a Data Abort, or a reply that names a missing
service/config field we cannot supply.

### B (fallback): the stock oracle

`TPU-STOCK-ORACLE.md`. Capture the first VII element and payload a stock
kernel delivers after the image loads. Needs a debuggable stock build or a
second phone: the 2026-11-14 attempt was a `user` build with no `adb root`.
Owner-gated; slot A is the way back, and stock rewrites `efs`/`persist`/
`modem_userdata`, so take a fresh NV backup afterwards.

### Decision record

| Route | State | Reopen / next |
| --- | --- | --- |
| A tachyon session | **closed, U486**: the service calls the core's `CreateClientSession`, which returns 12 (`UNIMPLEMENTED`; the `InternalCreateClientSession` stub), with the map held and the app-service gates patched | only a vendor library that implements it |
| C DBA compiler | **closed, U491**: `createSession` is OK under the hold, but the runtime's own sync is refused by the firmware (`error_code=9`, `Setup is not done yet`, HAL status 13), and the service wedges after repeated failed sessions; the compile request needs the graphics allocator and never reached it | only a stock/AP setup producer (route B) |
| B stock oracle | owner-gated, one failed attempt on a `user` build | owner's go; capture element + payload |
| GXP map / DCI / KCI / ext-cmd | closed by §2.6 | only with a new artifact or caller |
| Firmware static analysis | closed for xrefs; schema work possible offline | N6a only after A fails |

## 5. Program

**Rev 94 (U491): route C is closed; B is the only remaining producer.** The DBA
runtime's own `Hal::CreatePredictor` sync is refused by the firmware exactly as
the HAL's and the delegate's are, so no userspace path on this boot can perform
the one-time setup. A stays here as the record; B is owner-gated.

| # | Step | Signal that it passed |
| --- | --- | --- |
| C1 | Offline: inventory the DBA service's AIDL and models (**done, U487**: five interfaces, `model.tflite` 4.75 MB; `Bp` methods stripped, codes next) | the `onTransact` code table |
| C2 | One boot: `tpu-hold` first, then the chain, then `createSession` (**done, U488**: OK, but the runtime's device is wakelock 0 and powers down; no setup) | the session survives and a compilation can be created |
| C2b | **closed, U491**: the runtime's own `createSession` setup is refused (`error_code=9`, HAL status 13), and the service wedges after repeated failed sessions; the compile request never ran | no `ICompilation` |
| C2c | **done, U491**: parse the 80-byte reply (status header message length 1, then length 72, binder at 12, 4×int64, bool, int32) and build the `createCompilation` request (transaction 3: int32 1, `AHardwareBuffer_writeToParcel`, int32 1, empty `CompilationConfig` length 4) | a compiled model; **not reached** (allocator missing, then service wedged) |
| C3 | Replay/capture: record the 48-byte setup element and its payload, then run the model | a correct output from a real model |


| # | Step | Signal that it passed |
| --- | --- | --- |
| A1 | Offline: inventory the tachyon service, its C/NDK API, the existing clients | **done, U476**: exports, rc file, `tpu-binder-client.c` |
| A2 | One boot: register the service (`binderfs` + `servicemanager` + tachyon), no TPU needed | `IComputeService/default` in `/tmp/ts.log` |
| A3 | One boot: drive `tpu-binder-client` with a session config | a reply parcel with a session handle, or a named missing field |
| A4 | One boot: TPU up, `gxp-stock.ko`, map held, then A3; read the cmdq | a producer element (record bytes) or a handler line |
| A5 | One boot: replay the captured/passed setup through `edgetpu-run` | no gate line; VII accepted |
| A6 | G1-G3: register a graph, invoke, compare with the CPU reference | a correct model output; `omamobile-tpu --selftest` 0 |
| B1 | Owner-gated stock oracle | the exact setup element and payload |
| N6a | Offline, only if A fails: the handler's payload schema | a field table the builder reproduces |

### A2: register the tachyon service (no TPU, no reboot)

```sh
R=/usr/lib/omamobile-vendor/edgetpu/root      # the package path the chain uses
mountpoint -q /dev/binderfs || mount -t binder binder /dev/binderfs
mountpoint -q $R/dev/binderfs || mount --bind /dev/binderfs $R/dev/binderfs
for n in binder vndbinder; do ln -sfn /dev/binderfs/$n /dev/$n
  ln -sfn binderfs/$n $R/dev/$n; done
chmod 666 /dev/binderfs/binder /dev/binderfs/vndbinder
PRELOAD="/system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so" \
  TPU_UID=0 TPU_GID=0 LOG=/tmp/sm.log /root/tpu-exec.py daemon sm \
  /system/bin/servicemanager /dev/vndbinder
PRELOAD="/system/lib64/libsegvshim.so /system/lib64/libnosid.so /system/lib64/liblazysvc.so /system/lib64/libpermissionshim.so /system/lib64/libabortshim.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so" \
  TPU_UID=1000 TPU_GID=1000 LOG=/tmp/ts.log /root/tpu-exec.py daemon tachyon \
  /vendor/bin/hw/com.google.edgetpu.tachyon-service
sleep 2; grep -a "IComputeService\|register" /tmp/ts.log
```

Pass: the registration line. Stop: `Binder ioctl to obtain version failed22`,
which means the chroot node is not a real binderfs device (U235) — bind-mount
`/dev/binderfs` into the chroot, never symlink a private binderfs copy.

### A3: the session client

A2 is done (U477): the service registers, and `tools/tpu-tachyon-client.c`
(a bionic C-API client) resolves it through the vendor library in 5-8 ms. The
direct `libtachyon_core` constructor is the service-side stub and is closed
(U480).

```sh
# A2 running (sm on /dev/vndbinder, tachyon service registered), then:
R=/var/lib/omamobile-tpu/chroot; export R
TPU_UID=10123 TPU_GID=10123 PRELOAD="..." \
  /root/tpu-exec.py run /vendor/bin/tpu-tachyon-client
```

The HAL refuses a root caller ("The client is not an app. UID: 0"), so run it
as an app UID; privileged sessions then need
`com.google.edgetpu.IEdgeTpuAppService/default`, which must be started first.
Pass: `createSession -> status` with a non-zero `ret[0]`; a "Failed to connect
to the EdgeTPU service" answer means that service is missing, not that the
config is wrong.

### A4/A5: capture the producer and replay it

Read the TPU cmdq after the session is up. If an element appears that our
client did not write, record its 48 bytes and its payload (read the payload's
iova through the same mapping); that is the setup message, and A5 is
`edgetpu-run mapped` with it. If the firmware prints a handler line instead,
the session reached the handler; then N4 (the HAL's sync in the same boot).

## 6. Runbooks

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

### R2: the experiment precondition (U463)

`omamobile-tpu.service` is the only loader of `janeiro` (blacklisted in
`vendor/modprobe.d/omamobile-tpu.conf`) and its `tpu-hold` owns the boot's
single power-up. A manual client must be the first opener:

```sh
tools/phone-ssh 'systemctl stop omamobile-tpu; systemctl mask omamobile-tpu'
tools/phone-ssh 'sync; systemctl reboot'
# after the reboot, load the driver by hand and wait for the node:
tools/phone-ssh 'modprobe janeiro; i=0; while [ ! -e /dev/janeiro ] && [ $i -lt 40 ]; do sleep 0.5; i=$((i+1)); done; ls -l /dev/janeiro'
# then the chroot view:
tools/phone-ssh 'R=/var/lib/omamobile-tpu/chroot; mountpoint -q $R/dev || mount --bind /dev $R/dev; ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc; ln -sfn janeiro $R/dev/edgetpu; ln -sfn janeiro $R/dev/edgetpu-soc'
```

After the experiment: `systemctl unmask omamobile-tpu; systemctl start
omamobile-tpu`. A hand `mknod` without `modprobe` gives a node with no driver
(U463).

### R3: the `seq` sweep (one boot, R2 done)

```sh
R=/var/lib/omamobile-tpu/chroot; export R
TPU_TIMEOUT=40 \
PRELOAD="/system/lib64/libnosid.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so" \
TPU_UID=0 TPU_GID=0 \
  /root/tpu-exec.py run /vendor/bin/edgetpu-run-seq seq \
  /vendor/etc/hal-sync.bin /vendor/etc/setup-hal-t1.bin
dmesg | grep -aE 'vii-elem|vii-payload iova|Setup is not done|No global|too small|already done' | tail -40
```

`tpu-exec.py` takes the mode word and then the files. Without `seq` the binary
falls through to its HAL path (`create device status: 13`). `SEQ_*` knobs do
not reach the target; defaults are code 1, `+10` 0x0b, `+12` 0, hold 3 s.

### RA: route A in one boot

1. R2 (unit masked, fresh boot, `modprobe janeiro`), then power the TPU:
   `/root/tpu-hold` (the runner's hold), `ls -l /dev/edgetpu`.
2. `insmod /root/gxp-stock.ko`; then `/root/gxp-tpu-connect 1 300` and keep it
   holding (it allocates the VD, maps the TPU queues and takes the wake lock;
   U228).
3. A2 (binderfs + sm + tachyon service), then A3.
4. `dmesg | grep -aE 'Setup is|No global|too small|already done|vii-elem'`.
5. Unmask and start the unit; the next boot restores it.

### R4: Ghidra (laptop)

```sh
/opt/ghidra/support/analyzeHeadless /tmp/ghidra-tpu proj \
  -import logs/tpu/fw/edgetpu-janeiro.fw -processor ARM:LE:32:v7 \
  -scriptPath logs/tpu/ghidra -postScript DumpSetupHandler2.java
```

Use **`0x100c16f0`** as the entry and `0x100c16f0..0x100c1d50` as the range.
Capstone is fine for "which instruction touches offset X" in a known function;
it is not a substitute for the Ghidra project when the image is unaligned.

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

## 7. Decisions and do-not-repeat

- **Do not read a VII response's `reserved` bytes as a status.** Use `seq`,
  `code` and `retval`.
- **Do not call `+12` the setup type**, and do not re-run a payload-type
  sweep: U464, U466 and U467 closed it.
- **Do not compare a whole response word against a code.** Compare
  `word2 & 0xffff` (U467).
- **Do not build the module in the arm64 container with the cached clang.**
  It is x86-64; build natively with `PATH=$CL/bin make ARCH=arm64 LLVM=1
  O=$KOUT M=drivers/edgetpu modules` (the fresh `.ko` lands in the worktree).
- **Do not take `0x100c16c0` as the handler's entry.** It is `0x100c16f0`
  (rev 90 restored this).
- **Do not scan instruction text for `#0x159`.** The setter is
  `strb r2, [r3]` with `addw r3, r4, #0x159` three instructions earlier.
- **Do not run a manual client while `omamobile-tpu.service` is active**;
  mask, reboot, `modprobe janeiro` (U463).
- **Do not `mknod` the TPU node instead of loading the module** (U463).
- **Do not hardcode the node's major.**
- **Do not pass the payload files without the mode word.**
- **Do not retry** the element-code sweep, the KCI 6 class sweep, KCI 15/16,
  the `first_open` hypothesis, the DBA/HAL setup producers, or the payload
  type sweep.
- **Do not sweep the element's `+9`, `+10` or `+12`** (U458/U460, U469, U470).
- **Do not patch the firmware.** GSA authentication and `BodyHash` close it.
- **Do not run another static xref scan of the firmware.** U471/U472 closed
  it; GSA relocates the image.
- **Do not use the gate's `type %d` as an oracle.** U475 proved it is a
  constant.
- **Do not expect the A17 HAL or the delegate to send the right setup.** Both
  send the obsolete 128-byte `RequestAllocation` (U79/U80), and KCI 6 with it
  answers `3` (U188).
- **Do not treat the GXP map, DCI, KCI or `START_OFFLOAD` as open.** §2.6 and
  U476 close all four; the first three have evidence, the fourth is not
  called by the stock driver.
- **Do not run the GXP-only boot again expecting setup.** Core 0 alive with
  the map held still gated (U225, U229).
- **Do not symlink a private binderfs copy into the chroot.** Bind-mount the
  host's `/dev/binderfs`; a symlinked copy answers `BINDER_VERSION` EINVAL
  (U235).
- **Do not claim a model or an inference until one runs.** G2 is the only
  evidence that counts.
- **50 % charge limit stays; stop the modem before every reboot.**
- **Slot B is marked (U416)**; keep resets few.
- **One power-up, never `rmmod`/`insmod` `janeiro`** (U381/U382): replace the
  module and reboot.
- **Document every negative.** A refuted hypothesis is progress.

## 8. References

- [TPU-STATUS.md](TPU-STATUS.md): the live status, newest first.
- [TPU-HISTORY.md](TPU-HISTORY.md): the full U-log (evidence, not
  instructions).
- [TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md): the owner-gated capture.
- `prompt.md`: the handoff with commands and the current state.
- `tools/edgetpu-run.c` (`seq`, `codesweep`), `tools/tpu-setup-payload.py`,
  `tools/tpu-exec.py`, `tools/tpu-binder-client.c`,
  `tools/tpu-core-session.c`, `tools/tpu-chain-exec.sh`.
- `logs/tpu/fw/edgetpu-janeiro.fw` (private), `logs/tpu/handler_asm.txt`,
  `logs/tpu/ghidra/`.
- `~/omamobile-kernel/wt-tpu-stable`, `out-tpu-stable`: the kernel and builds.
- `~/omamobile-kernel/gxp-stock`, `gxp-source-6.1`: the stock GXP port and its
  source.
- `out/stock-a17/janeiro.ko`, `out/reverse-abl/gxp.ko` (private vendor blobs).
- `/var/lib/omamobile-tpu/chroot`: the CP3A vendor chroot (private).
