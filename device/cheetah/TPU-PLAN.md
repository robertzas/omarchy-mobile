<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-15, rev 82): **the app service is the cross-domain wall; the
Tachyon session reaches it only on the system binder, where the Tachyon
service does not answer `create`.** U459 moved the vendor service to vndbinder
(pid 30684, registered `com.google.edgetpu.IEdgeTpuVendorService/default`) and
still got service 13: the vendor service is not the missing peer; the app
service is. A vendor-domain app service with a `libbinderperm.so` shim gets
past `IPermissionController` and fails at `SurfaceControl` from
`libandroid_runtime`; its system runtime cannot mix with the vendor
`libbinder`. The system vendor service (31771) and tachyon (31782), restarted
after the app service (22742), still leave the 29 KB client timing out at
`create`. U458 ran the 29 KB client on the vendor-domain chain with
`TPU_UID=10000`: `create: OK`, `uid=10000 privileged=1`, then
`createSession: NOT-OK ... service 13 "Failed to connect to the EdgeTPU
service"` (UID 1000 had returned service 12). The app service stays on the
system binder; a vendor-domain copy cannot link. The U443-built system-domain
client timed out at `create` on a fresh system chain. KCI 6 is closed: the
firmware's setup handler is FUN_100c16c0 and its dispatch is not static. U457
sent the KCI 6
`{u64 addr, u32 size, u32 class}` payload with class 14, 15 and 16 on a fresh
boot; every send answered 14 (UNAVAILABLE), so the code has no handler on this
image. U456 measured the real OPEN_DEVICE (`first 1`, `vcid 1`, ret 0) and it
does not open the gate. The consumer `FUN_100bd9b8` checks `+0x159`; the
writer of `+0x158` is the Thumb function `FUN_100c16c0`, which sets it to 1 at
`0x100c196e` and returns through the VII handler layer. Neither function has a
direct branch, absolute pointer or `movw/movt` reference in the raw image, so
their dispatch is relocated or built at load. The next work is that
registration path (G0a), not another KCI probe. The stock slot-A oracle stays
deferred (no debuggable stock image; the 2026-11-14 attempt was a `user`
build). No model has run and no inference is claimed.

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B (marked
successful, U416), CP3A firmware `b7dc1f6a…` (1,039,168 B) and CP3A HAL
(33,448,672 B). Battery at the owner's 50 % limit, on the charger. The current
boot's power-up is spent; the next device experiment starts with a clean boot.

## 0. How this plan runs

- **One change per boot.** A new code path or payload is tested alone; its
  result is named before the next boot.
- **One TPU power-up per boot.** The first `/dev/edgetpu` opener powers the
  island; a second open wedges the PSM (U381). A device client spends the
  boot's power-up; reboot before the next one. KCI door queries (`--gate`,
  `--json`, KCI 11) are safe and do not spend it.
- **The firmware's own log is the oracle.** A VII attempt is answered by
  `Setup is not done yet … type 0`; a setup attempt must produce a *different*
  firmware line (or none). `mailbox_attached`, KCI 9 `ret 0` and a `viiq`
  group are transport facts, not setup.
- **Evidence, not narrative.** Every claim names a U-record, a file line or a
  command output; logs live in `logs/tpu/` (private, never committed).
- **No blind sweeps.** Element codes, KCI 15/16 and the scalar sweeps are
  exhausted (U273-U277, U375-U380). A new attempt needs a measured string, a
  caller and a bounded hypothesis.
- **Owner gates.** Slot A, `--set-active`, every flash and every
  bootloader/radio/`devinfo`/`persist`/`efs*`/`modem*`/`vbmeta` write are
  per-step human gates (AGENTS.md §1). This session's authorization covers
  reboots, slot-B `push`, the firmware path under
  `/usr/lib/firmware/updates/`, and the private vendor chroot. It does not
  cover a fastboot write or slot A.
- **Containment.** Userspace experiments run in the vendor chroot as their own
  process; a `timeout` bounds every call that can hang. The chroot's `/dev` is
  bind-mounted and `/dev/edgetpu -> janeiro`; `/proc` is mounted when a test
  needs `map_base`.
- **Stop the modem before every reboot.** `systemctl stop omamobile-modem`
  first; it ends "failed" by design after ~40 s and costs one recovered UFS
  error-handler pass. Then `sync; systemctl reboot`.
- **Announce the screen.** A reboot or a display change is announced before it
  runs.

## 1. Target and the stacks

The goal is a real model on the Pixel 7 Pro's Edge TPU under Omarchy Mobile,
then a product path (`omamobile-tpu`) that can prove it and a package that
ships it.

```
model (TFLite / Edge TPU delegate / stock HAL)
        |  create device, map buffers, register graph, invoke
        v
mainline drivers/edgetpu (janeiro.ko)  <-- loads the firmware, no setup send
        |  /dev/janeiro (505:0)
        v
GSA / Trusty loads the A32; firmware edgetpu-janeiro.fw
        v
Janeiro TPU (gs201), one power-up per boot
```

Three userspace stacks can drive the same firmware:

| Stack | Library / firmware | What it does now |
| --- | --- | --- |
| CP2A, older | `libdarwinn_hal.so` 37,089,408 B, fw 985,344 B | sends one legacy code-0 element; gated (U404) |
| CP3A, current | `libdarwinn_hal.so` 33,448,672 B, fw 1,039,168 B | creates a group, finalizes, sends no element, blocks (U408) |
| DBA runtime, in-process | `libdarwinn_dba_hal_runtime.so` 3,785,000 B + CP3A fw | factory returns a HAL; `t[4]` opens the device, maps, and its sync is refused (U435-U439, U440) |

The stock Android stack on slot A is the behavioural oracle (partial U400;
a `user` build denied adb root). The live producer path is the vendor chroot.

**Firmware image facts (new, U440).** `edgetpu-janeiro.fw` (1,039,168 B,
sha256 `7ea9100f…`) is a raw ARM A32 image: a 0x1000-byte header, a 16-word
vector table at file offset 0x1000 (address `0x10001000`, link base
`0x10000000`), and a Thumb/A32 body up to about `0xfd000`. Its strings include
the four setup messages and the full `blaze-out/…/darwinn/firmware/` source
paths. A Ghidra raw-ARM analysis is available in `logs/tpu/ghidra/fw.log`.

## 2. Established facts

### 2.1 Transport (proven)

- The CP3A firmware loads through GSA/Trusty and powers up on our kernel:
  `power-up ok`, `loaded prod firmware (1.0 925724637)`, KCI 11 → 0,
  `fw_info=b7dc1f6a0000000003000000dd6f2d37` (U407).
- `EDGETPU_CREATE_GROUP` (`0x4014ed06`), event registration (`0x4008ed05`) and
  finalize (`0xed08`) return 0; `OPEN_DEVICE ret 0`, `mailbox_attached 1`
  (U404, U408, U428).
- The stock HAL and runtime run in the chroot; `/dev` must be bind-mounted and
  `/dev/edgetpu`/`-soc` must point at `janeiro`.
- The GXP side runs (U414): the vendor `gxp.ko` loads, `/dev/gxp` exists, and
  `gxp_fw_core0` starts core 0 (`Core 0 is alive!`,
  `TOP access from core 0 successful!`). The module is per-boot.
- Slot B is marked successful (`01 06 00 00`, U416), so a reset returns to B.

### 2.2 The gate (proven)

- Every VII command from userspace before setup is refused with
  `Setup is not done yet received a command of type 0` (`0xf000009`), before
  the command is dispatched. Element code, class byte, scalar fields,
  flatbuffer shape and payload are refuted as selectors (U117, U273, U277,
  U375-U380).
- The gate prints the **parsed command type** (0), so the payload is parsed
  first; the refusal is the missing one-time setup, not a bad element.

### 2.3 The runtime's "setup" is only a sync (new, U440)

Ghidra on `libdarwinn_dba_hal_runtime.so`, with the ELF image base fixed
(0x100000, so add it to the old file-relative addresses):

- `0x1610cc` (now `0x2610cc`) is `VirtualDevice::Setup`. It locks
  `this+0x1a0`, returns success if `this+0x198 & 1`, builds one 0x28-byte
  command entry per object on `[this+0x68, this+0x70)`, calls
  `FUN_00261744` for each with the cluster byte from `this+0x248`, and on
  success sets `this+0x198 = 1`. `FUN_00261744` logs
  `Sync VII command enqueue failed temporarily. Re-trying.` and
  `Sync VII command failed: error_code=%u`. The failure formatter is
  `Firmware setup failed for commands[%d], cluster_id_bitset in hex: %x.`
  This is the runtime's *own* command sync, not the firmware's one-time setup.
- `0x160df4` (`0x260df4`) is a fatal-error formatter
  (`Virtual device has encountered a fatal error: %s.`), not a setup sender.
- `0x160d54` (`0x260d54`) is the caller: check fatal error, then `Setup`.
  `0x1629d0` (`0x2629d0`) calls `Setup`, then `FUN_00261bd4` ("execute
  deferred requests").
- Therefore the type-0 element observed in U435-U439 is the runtime's **sync**
  command. The firmware's setup must be done before any client; no AP HAL
  performs it on this path (also U274 for the big HAL).
- **The DBA service does not send it either (U451).** It loads its
  `libdarwinn_dba_hal_runtime` and waits for a client; its
  `VirtualDevice::Setup` is the same sync. The `error_code=9` lines in the
  chain log are the HAL's `file.cc:1506`/`VirtualDevice::Setup`, not the
  DBA's; U447's "the DBA sends the setup" is withdrawn.
- **U453: the delegate reaches the same sync.** With the app service's
  `getEdgeTpuFd` patched and the delegate on the system binder domain, the
  delegate's create gets a device fd and sends the runtime's type-0 sync; the
  firmware answers KCI 9 with `Setup is not done yet ... type 0`. The
  app-service permission is therefore no longer the blocker; the firmware
  setup is.

### 2.4 What is not the setup (refuted; do not repeat)

- KCI codes 0-14, 19, 21 (U336); KCI 15/16 are A17-only and reject host-built
  elements (U370-U380); KCI 8 is UNIMPLEMENTED (U373).
- The CP2A HAL's entry[3] sends the legacy code-0 element and gates (U404);
  the CP3A HAL's entry[3] sends nothing and blocks (U408); `entry[1]` hangs
  without `/dev` (U405).
- The shipped `janeiro.ko` has no setup sender:
  `mobile_firmware_setup_buffer` is the image load (U409/U410).
- The stock CP3A driver's fops match the mainline driver (U431).
- The GXP core start alone (U223/U225), the TPU→GXP mailbox map (U228/U229),
  the map inside the runtime's own create (U437), and six seconds of map with
  core 0 before the command (U439) all leave the gate closed.
- Preloading `libcutils.so` and removing the pthread interposers was not the
  DBA block (U426); the block was the preload constructor's `g_dl_mutex`
  (U427).
- `mailbox_attached` is the VII mailbox, not the firmware setup (U428).
- `Hal::CreatePredictor` is typeinfo, not the setup sender (U431).

### 2.5 The firmware's setup command and KCI 6 (new lead)

The A17 firmware's own strings, in the VII-handler rodata:

```
Setup is not done yet received a command of type %d.
Global scratch is too small to for fallback array allocator, %u bytes needed.
Setup is already done, yet received another setup command.
No global scratches were provided in setup command.
```

This is a **distinct setup command with a list of global scratch buffers**,
sent once per firmware boot, outside the gated VII command path. Two
observations make **KCI code 6** the prime suspect:

- The kernel's KCI enum deliberately skips 6 (`KCI_CODE_SHUTDOWN = 7`), and
  `edgetpu-fs.c` calls it "the one code the header leaves out"; the stock
  `janeiro.ko` has no named sender for it either, so it is a firmware/private
  command, not a normal device operation.
- Code 6 **parses its DMA payload**: a zero/short payload answers `3`
  (invalid argument), and the same code with a mapped 512 KiB scratch and the
  HAL's 128-byte type-5 payload answered `12` (unimplemented) on the A14
  image (U276). No other absent code changes response with the descriptor.
- The bad-payload response `3` is consistent with "No global scratches were
  provided in setup command": a zeroed descriptor reads as an empty scratch
  list. U269 declared the route closed because every early payload answered
  3, but U272 showed an implemented code (21) also answers 3 for a bad
  payload; the uniform 3 was not evidence of a missing handler. U276 then
  reopened it. The handler exists; the payload schema is what is missing.

The response `12` on A14 means that image's handler is not implemented; the
A17 image is the one to test, and its firmware log is the oracle.

**G0b result (U441): negative.** On the A17 image, every KCI-6 payload shape
(zero; 16 and 4096 zero bytes; a mapped 64 KiB `kci_scratch` with 16-, 20- and
32-byte payloads; the 24-byte `{addr, size, 0}` descriptor) answers `14`,
`KCI_ERROR_UNAVAILABLE`, with no setup or scratch line. `14` is not the
`INVALID_ARGUMENT` (3) a missing schema would give, but it is also not a
success; code 6 is not the setup channel as probed. **U456 reopens the
payload, not the channel:** the consumer accepts a size class of `0xe..0x10`;
every U441 payload used class 0. Do not repeat those shapes; test class 14-16
in G0b2.

**U442: the payload is not the type.** The U435 runtime payload (80 bytes) was
replayed with each byte set to `5`, one at a time; every gated run still logged
`Setup is not done yet ... type 0`, and none logged `Could not parse Command
flatbuffer`. A `T10=5` run with the 24-byte scratch descriptor also gated.
This repeats U18's all-`0xFF` control at every byte: the gate precedes the
payload parse, so the `%d` is a constant or a per-context state. The payload
and element-header routes are closed; G0a/G0c are next.

**U453: the delegate now produces the sync, not the setup.** The delegate's
create (system binder domain, `TPU_LP="$SYS_LP"`) gets the fd from the
patched app service and sends the runtime's type-0 sync; the firmware refuses
it with KCI 9 exactly as it refuses the HAL's. `gate_lines` 1 -> 4 on the
run. The next producer to find is the firmware's own type-5 setup command
with its global scratches (U262, G0a), not another app-service or sync path.

**U454: the element header and the KCI gap are closed, and the real NN
service is another sync sender.** The u32 at element `+12` is reserved: every
value 1..200 answers `0x9 / 0x14140000`, while 0 answers the gate; the earlier
`E12=0x35614856` run never applied the field (the pushed tool predates E12),
so the HAL's queue word was garbage, not a type. KCI 17-31 are now measured:
17/18/23/28-31 are UNIMPLEMENTED, 25/26/27 are the only
FAILED_PRECONDITION codes, 20 is a successful no-op (zero `kci_result`, no
setup line, and a following VII element still gates), and 15/16/22/24 are
INVALID_ARGUMENT. The real A17 NN HAL service starts with
`libdarwinn_hal.so` and sends the 128-byte type-5 command through VII; the
firmware refuses it with the same `type 0` gate, and the service aborts at
`hal_ != nullptr` / `IDevice` registration after its status 2 and
CompilerSpawner EOF. `getDspFd` is a stub but the NN service's connector has
no `GetDspFd`, so it is not the cause; `/dev/gxp` is present on this boot.

### 2.6 The stock chain

The vendor Tachyon chain runs (U422): servicemanager on `/dev/binder`, the
vendor servicemanager on `/dev/vndbinder`, the CP3A app service, tachyon and
the vendor service. `libgxp.so` exports the full AP handshake
(`GxpCapi_CreateRuntime`, `GxpCapi_CreateDevice`, `GxpCapi_ConnectTpu`,
`GxpCapi_CreateTpuInteropHandle`), but the stock tachyon service depends on
`libtachyon_core.so` and the AIDL NDK, not directly on the CAPI; the raw
ioctl replay (U228) completed `ConnectTpu`'s kernel side and did not unblock
the gate. This route stays as G0c, below KCI 6.

### 2.7 The KCI OPEN_DEVICE detail (rev 78 hypothesis)

The stock open is a KCI command, not a VII element:

```c
struct edgetpu_kci_open_device_detail { u16 mailbox_id; u16 vcid; u32 flags; };
/* flags bit 0 = first_open */
cmd.code = KCI_CODE_OPEN_DEVICE;          /* 9 */
cmd.dma = { detail_dma, sizeof(detail), BIT(mailbox_id) };
```

The driver sends the detail only when `vcid >= 0`
(`edgetpu_kci_open_device`, vendor `edgetpu-kci.c`); with `vcid < 0` it sends
the command with no payload. `edgetpu_mailbox_activate()` sends it only when
the mailbox bit is not already in `eh->fw_state`, and the group create passes
`first_open = !group->activated` (vendor `edgetpu-device-group.c`). The
firmware's `+0x159`/`+0x158` are the two bytes a copy of that 8-byte detail
would land on at `this+0x155..0x15c` (`+0x159` = `flags` low byte, the
`first_open` bit; `+0x158` = `vcid` high byte). This is a hypothesis, not a
measurement.

**The debugfs sender cannot test it.** `edgetpu_kci_debugfs_send()` builds a
zeroed `struct edgetpu_command_element` and sets only `code`, `dma.address`
and `dma.size`; `dma.flags` stays 0. A code-9 send through `kci_send` is
therefore an OPEN_DEVICE with no mailbox mask, not the stock open. The
`kci_send_v` ioctl has the same zero flags. Do not read a code-9 debugfs
answer as the stock open's answer.

**G0g measures the real one** with a kprobe on `edgetpu_kci_open_device`
(`mailbox_id=$arg2`, `vcid=$arg3`, `first_open=$arg4`) on the first group
create of a fresh boot. The group create is the boot's one power-up; no
payload is sent. **Pass:** `first_open=1` and `vcid>=0` means the driver
sends the stock open, so the producer is the dispatcher's struct copy or a
different command and G0a continues. **If `first_open=0` or `vcid<0`:** the
open path is the bug; fix the group create/VCID (or add a first_open sender)
and repeat once. This is a measurement, not a sweep.

## 3. Program

Milestones, in order. Each step has one command set, one expected signal, a
stop condition and a rollback.

| # | Step | Signal that it passed |
| --- | --- | --- |
| G0a | Offline: locate the gate/setup handler in the A17 firmware | **partial (U455/U457: consumer `FUN_100bd9b8`; `+0x158` writer `FUN_100c16c0`; dispatch open)** |
| G0b | One boot: KCI 6 with a probed payload, firmware log watched | **negative (U441: `14` = `UNAVAILABLE`, no setup line)** |
| G0f | One boot: KCI 25/26/27 with a payload and the firmware log watched | **negative (U454: 9 with the type-5 payload and scratch; no setup line)** |
| G0g | One boot: kprobe the real OPEN_DEVICE args on the first group create | **negative (U456: first 1, vcid 1, ret 0; the gate remains)** |
| G0b2 | One boot: KCI 6 `{addr,size,class}` with class 14/15/16 | **negative (U457: class 14/15/16 all 14)** |
| G0c | One boot: the real `libgxp`/stock Tachyon interop | **negative (U443: chain up; the A17 core's createSession is unimplemented)** |
| G0e | One boot: the A17 NN HAL's `prepareModel` through the NNAPI runtime | a new setup line, or no gate line |
| G0d | Owner-gated stock slot-A capture | the setup bytes stock sends |
| G1 | After setup: sync/register a graph | no gate line; VII accepted |
| G2 | First inference | model output matches the CPU reference |
| G3 | Product path | `omamobile-tpu --selftest` exits 0; package ships |

### G0a: find the setup handler in the firmware (offline, no phone)

The firmware is a raw A32 image at link base `0x10000000`
(address = base + file offset). The Ghidra project and scripts are in
`logs/tpu/ghidra/`; the analysis log is `fw.log`. Work items, in order:

1. Find the **KCI command dispatch**: scan the image for runs of code pointers
   (`0x10001000..0x100d0000`) — a 22+ entry table is the KCI or mailbox
   handler table — then decompile the entry for code 6 and its callee.
2. Find the **log-site table**: the four setup strings have no direct
   32/64-bit pointer in the image (checked), so the `log_embedded` table
   stores them indirectly. Locate the table by its file/line records
   (`vii_handler_layer.cc`, lines around 247) and the code that indexes it.
3. Identify the **setup command payload**: the handler must read a scratch
   list. Record the field offsets and the expected element/command type
   before building any payload.
4. **Pass:** the handler's code and the exact payload layout. **Stop:** if the
   image is position-independent with no resolvable table, record that and
   fall back to G0b's black-box probing.

**Result (U455, partial):** the setup consumer is `FUN_100bd9b8`. It returns
9 while `*(char *)(this + 0x159)` is clear; when set, it clears the byte and
(with `+0x158` set) reads the global scratch list from
`*(this + 0x214) + 0x148`, accepts a size class of `0xe..0x10`, and calls the
buffer methods. The four setup strings have no direct references; they are in
the indexed log table. The producer that sets `+0x159`/`+0x158` is the open
item. The A14 `edgetpu-kci.h` has codes 0-14 with 6 skipped, so 25/26/27 are
A17-specific; its command-element layout matches `make_elem`. Next: find the
`+0x159` writer (Ghidra callers/vtable of `FUN_100bd9b8`) and the payload
fields, not another element-type sweep.

Tools: `logs/tpu/ghidra/MarkEntries.java` (vector-table functions),
`DumpDecomp.java`/`DumpMore.java` (runtime), capstone (`tools/tpu-fw.py`).
Private inputs: `logs/tpu/fw/edgetpu-janeiro.fw`.

### G0b: KCI 6 firmware-log probe (one fresh boot)

**Why:** code 6 is the only KCI code that examines its DMA payload. A zeroed
payload should make the setup handler log "No global scratches were provided
in setup command." if code 6 is the setup channel; a different line (or
silence) sends us to G0c.

**Setup:** fresh boot, stop the modem, verify `omamobile-tpu --gate` is `ok`
and `spent:false`. Mount the chroot's `/dev`, link `/dev/edgetpu`, and start
`/root/tpu-hold` so the TPU is powered once (the hold owns the boot's
power-up). Do **not** run the DBA harness in this boot.

**Probe order (same boot, KCI sends are cheap):**
1. Control: KCI 11 → 0 (transport).
2. Code 6 with no payload (`kci_payload` empty, `kci_dma=0`): read
   `kci_last` and `dmesg` for setup/scratch lines.
3. `kci_scratch` 64 KiB; record its `tpu_addr` from dmesg; write
   `{u64 addr, u32 size, u32 0}` at offset 0 of the payload, set
   `kci_dma=1`, send 6. Read the response and the log.
4. `{u32 count=1, u32 0, u64 addr, u32 size}` (20 bytes) and a two-entry
   vector (32 bytes), same descriptor.
5. `{u64 addr, u64 size}` (16 bytes) and `{u64 size, u64 addr}` as controls.

**Pass:** a new firmware line naming setup or scratch (the handler is
identified), or `kci_last 0` (setup accepted). **Stop:** a reset, an oops, or
the KCI door stops answering (`-EIO`/`-110`); do not sweep past a failed
send. **Rollback:** reboot; the slot is marked and the hold dies with the
boot.

### G0b2: KCI 6 size-class probe (U457: negative, closed)

The consumer `FUN_100bd9b8` accepts a size class of `0xe..0x10` (14-16).
One fresh boot, `tpu-hold`, a 64 KiB `kci_scratch`, three sends with
`{u64 addr, u32 size, u32 class}` for class 14, 15 and 16. **Result (U457):
negative.** Every send answered `14` (`UNAVAILABLE`), like class 0, with
`ERR power_manager_interface.h:128` and no setup/scratch line. Code 6 is
closed; do not send it again. **Stop:** a reset or a send that stops
answering. **Rollback:** reboot; the slot is marked.

### G0c: the real GXP/tachyon interop (one boot, attended)

Only if G0b is negative. Stock's AP handshake is not the raw ioctl replay:
`libgxp.so` exposes `GxpCapi_CreateRuntime` / `CreateDevice` /
`CreateTpuInteropHandle` and the request API. The stock tachyon service and
`libtachyon_core.so` are the call-order oracle; the app service reaches them
over AIDL. Run the vendor chain with binderfs (U422/U230), then drive one
client session through `libtachyon_core.so`/the AIDL interface and watch the
firmware log. A new firmware line is the pass; a reset is the stop. Attended,
on the charger, with the log streamed.

**Result (U443): negative.** The chain is fully up and the AIDL reaches the
tachyon service, but `createSession` returns `Non-ok status from HAL` at
`TachyonCore_CreateClientSession`; the cheetah A17 core is the 1,015,720-byte
stub whose internal create is unimplemented (U162), and the service's own VII
sync still logs the gate. The A17 NN HAL, not the Tachyon core, is the
producer; go to G0e.

### G0e: the A17 NN HAL and the firmware setup (in progress)

The cheetah producer is the A17 NN HAL, `libdarwinn_hal.so`, reached through
the NNAPI runtime. The DBA service is **not** a producer: it loads its
`libdarwinn_dba_hal_runtime` and waits for a client, and its
`VirtualDevice::Setup` is the same per-cluster sync as the HAL's
(U440/U451). `out/neuralnetworks/libneuralnetworks.so` is the runtime;
`tools/tpu-nnapi.c` is the bionic NNAPI client.

**Result (U444-U451):** the chain starts every service. The HAL's init sends
its sync and the firmware answers `error_code=9`
(`Firmware setup failed for commands[0]`); the DBA sends nothing (U451). The
HAL's AIDL service starts (`IDevice/google-edgetpu`) but its internal `hal_`
stays null. The GXP map conflicts with the HAL's VD and its release reset the
phone (U451). The NNAPI client waits for `IDevice/default` and times out.

**Runbook (one boot, attended):**

```sh
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh 'TPU_ROOT='"$R"' NO_DELEGATE=0 NO_HAL=0 HAL_ONLY=1 DBA=1 \
  RUN_UID=0 HAL_PRELOAD=/system/lib64/libpropsshim-gs201.so bash -s' \
  < tools/tpu-tachyon-run
# the HAL log: grep -a -E 'Sync VII|Firmware setup|hal_' /tmp/tpu-tachyon.log
tools/phone-ssh "R=$R TPU_UID=0 TPU_GID=0 \
  PRELOAD='/system/lib64/liblogstderr.so /vendor/lib64/libnometrics.so' \
  /root/tpu-exec.py run /root/tpu-nnapi"
```

**Result (U454):** the real A17 NN HAL service runs and sends the same
128-byte type-5 command through VII (`vii-payload` at `0xffefb000`); the
firmware answers `Setup is not done yet ... type 0`. It then aborts at
`Check failed: hal_ != nullptr` / `Could not register NNAPI IDevice service`
after `Non-ok status from HAL: 2` and the CompilerSpawner EOF, neither of
which is the gate. The service is another sync sender.

**Next:** the `+0x159` producer and the setup payload fields (G0a); phase D
was measured and its dma-buf run is confounded by the U455 reload, so do not
repeat it. The stock slot-A oracle stays last. **Pass:** a setup line and
the HAL's init 0; **stop:** a reset. One change, one boot.

### G0f: KCI 25/26/27 (next, one boot)

**Result (U454): negative as probed.** Codes 25/26/27 answer 9 with a 16-byte
zero payload and again with the 128-byte type-5 command as a 64 KiB
`kci_dma` descriptor whose scratch vector names that range; `kci_result` is
the untouched payload and no setup/scratch line appears. They are gated
consumers, not the setup. Do not spend another boot on this payload shape;
read their handlers in the firmware (G0a) before another send.

### G0g: the real OPEN_DEVICE (next, one fresh boot)

**Why:** rev 78's producer hypothesis is the KCI code 9 detail's
`first_open` bit (§2.7). The stock driver sends it with
`dma.flags = BIT(mailbox_id)` and the 8-byte detail; the debugfs sender
cannot (zero `dma.flags`). No run has measured the driver's actual
`mailbox_id`, `vcid` or `first_open`.

**Runbook (R7 below):** fresh boot, arm the kprobe, run one group create as
the boot's only TPU client (`edgetpu-run-new raw`), read the trace, disarm
the probe. **Pass:** the trace shows the open call with `first_open=1` and
`vcid>=0`; then the producer is not this call and G0a continues with the
struct-copy path. **If the trace is empty**, the mailbox bit was already in
`eh->fw_state` (the open was skipped) or the function was inlined: record
which and do not send a payload. **If `first_open=0`/`vcid<0`:** the group
create's open is not the stock open; fix the VCID/first_open path before any
new KCI probe. **Stop:** a reset or an oops. **Rollback:** reboot; the slot
is marked and the hold dies with the boot.

**Result (U456): negative.** The fresh boot's raw mode logged
`OPEN_DEVICE: mailbox_map 0x2 priv 1 vcid 1 first 1 state_ret 0`,
`OPEN_DEVICE ret 0` and `finalize: kci_finalized ret 0`; the 16 type8
commands still answered `0xf000009`. The stock open is sent and accepted and
does not set the setup flag. The kprobe could not be armed because tracefs is
`/sys/kernel/tracing` on this kernel, not `/sys/kernel/debug/tracing`; the
driver's own debug print gave the args, so the measurement is complete.

### G0d: stock oracle (owner-gated)

`TPU-STOCK-ORACLE.md` remains the last resort. A debuggable stock build (or a
second phone) would capture the setup bytes directly. The previous attempt
(U400) ran on a `user` build that denied adb root, dmesg and vendor files;
nothing is claimed from it. Do not ask for slot A again without a new
debuggable image or a second device.

### G1: the first sync/register (one boot, after a setup pass)

With the setup accepted, the DBA harness's `MODE=dev` must reach a different
firmware answer than `0xf000009`. If code 6 setup is injected while the
runtime holds the device, the harness writes the KCI setup from its `open`
hook before the first sync (the debugfs path is global, not per-fd). Then:
create the device, read `viiq`, and only then create a predictor
(`t[6]`/`t[7]`) and register a compiled graph. Pass: a VII response that is
not the gate and a `viiq` entry with a real sequence. Stop/rollback: reboot.

### G2: first inference

Use a small TPU-compiled model through the stock delegate or the DBA client,
compare with the CPU reference, and record the model hash, tensor counts,
`uname -r` and the date. Only a real inference writes
`/var/lib/omamobile/tpu-setup-proven`; `omamobile-tpu --selftest` then exits 0.

### G3: product and docs

`omamobile-tpu` keeps claiming no setup until the marker exists. Add the
inference check to the package test against a fake door. Update
`TPU-STATUS.md`, `TPU-HISTORY.md`, this plan, `prompt.md`, the package
version and `docs/DEVICES.md`; run `tools/pr-check`; no identifiers or vendor
blobs.

## 4. Gated runbooks

### R0: read-only baseline

```sh
tools/phone-ssh --fresh 'uname -r; omamobile-tpu --json; omamobile-tpu --gate'
tools/phone-ssh --fresh 'cat /sys/class/power_supply/max170xx_battery/capacity'
tools/phone-ssh --fresh 'systemctl is-active omamobile-modem; cat /proc/uptime'
```

Stop if the gate is not `ok`, `spent:true`, or the battery is not at the
50 % limit.

### R1: clean boot (announce it; stop the modem first)

```sh
tools/phone-ssh 'pkill -f "[e]dgetpu-run-new"; systemctl stop omamobile-modem'
# wait for the unit to end ("failed" by design, ~40 s), then:
tools/phone-ssh 'sync; systemctl reboot'
# after it returns: uptime < 150 s, gate ok, spent:false
```

The bracket in `[e]dgetpu-run-new` is required: an unbracketed `pkill -f`
matches the remote shell's own command line and kills it before the reboot.

### R2: chroot device view

```sh
R=/var/lib/omamobile-tpu/chroot
mountpoint -q "$R/dev" || mount --bind /dev "$R/dev"
ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc
ln -sfn janeiro "$R/dev/edgetpu"; ln -sfn janeiro "$R/dev/edgetpu-soc"
```

### R3: G0b KCI probe

```sh
D=/sys/kernel/debug/edgetpu/janeiro
setsid /root/tpu-hold >/tmp/hold.log 2>&1 &
sleep 3; dmesg | grep -E 'power-up|Core 0|kci' | tail -5
printf '11\n' >"$D/kci_send"; sleep 1; cat "$D/kci_last"
printf '6\n'  >"$D/kci_send"; sleep 1; cat "$D/kci_last"
dmesg | grep -iE 'setup|scratch|kci' | tail -20
# mapped scratch variants (the payload is copied into the scratch):
printf '65536\n' >"$D/kci_scratch"; sleep 1
dmesg | grep kci_scratch | tail -1        # learn tpu_addr
# write the candidate bytes to kci_payload, then:
printf '1\n' >"$D/kci_dma"; printf '6\n' >"$D/kci_send"
sleep 1; cat "$D/kci_last"; dmesg | grep -iE 'setup|scratch' | tail -10
```

**Pass:** a new firmware line naming setup/scratch, or `kci_last 0`.
**Stop:** reset, oops, or a send that no longer reaches the firmware.
**Rollback:** reboot.

### R4: the DBA harness (after a setup pass)

```sh
printf 'dev' >"$R/tmp/tpu-mode"; printf '1' >"$R/tmp/tpu-hold"
setsid sh -c "MODE=dev TPU_WAIT=1 \
  LD_PRELOAD=/vendor/lib64/libnometrics.so:/system/lib64/libhalharness.so \
  exec chroot $R /vendor/bin/edgetpu-run-new >/var/tmp/h19.log 2>&1" &
sleep 8; grep -aE 'dev:|entry|gxp:|tpufd' /var/tmp/h19.log
cat /sys/kernel/debug/edgetpu/janeiro/viiq
dmesg | grep -iE 'janeiro|finalize|OPEN_DEVICE|setup' | tail -20
omamobile-tpu --json
```

**Pass:** a firmware answer other than `0xf000009`, a `viiq` entry with a
real sequence, or a predictor call that returns. **Stop:** the same gate line
after 15 s, a reset or a second power-up. **Rollback:** reboot.

### R5: harness rebuild (laptop, pinned clang)

```sh
CL=$HOME/.cache/omamobile/toolchain/clang-r596125/bin/clang
"$CL" --target=aarch64-linux-android30 -DPROBE_AS_SO -shared -fPIC \
  -nostdlib -fuse-ld=lld -o out/tpu-client/libhalharness.so \
  tools/tpu-hal-harness.c
tools/phone-ssh "cat > /var/lib/omamobile-tpu/chroot/system/lib64/libhalharness.so" \
  < out/tpu-client/libhalharness.so
```

### R7: kprobe the real OPEN_DEVICE (one fresh boot)

```sh
# fresh boot, then:
D=/sys/kernel/debug/tracing
grep -q edgetpu_kci_open_device "$D/available_filter_functions"
echo 'p:etopen edgetpu_kci_open_device mailbox=$arg2 vcid=$arg3 first=$arg4' \
  > "$D/kprobe_events"
echo 1 > "$D/events/kprobes/etopen/enable"
echo > "$D/trace"
R=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "R=$R TPU_UID=0 TPU_GID=0 TPU_TIMEOUT=60 \
  PRELOAD='/system/lib64/libnosid.so /system/lib64/liblogstderr.so \
  /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so' \
  /root/tpu-exec.py run /root/edgetpu-run-new raw"
tools/phone-ssh "grep etopen $D/trace"
tools/phone-ssh "echo 0 > $D/events/kprobes/etopen/enable; \
  echo '-:etopen' >> $D/kprobe_events"
```

**Pass:** one or more `etopen` lines; record `mailbox`, `vcid`, `first`.
**Empty trace:** the open was skipped or inlined; record it, do not send a
payload. **Stop:** a reset. **Rollback:** reboot.

### R8: KCI 6 size-class probe (one fresh boot)

```sh
D=/sys/kernel/debug/edgetpu/janeiro
setsid /root/tpu-hold >/tmp/hold.log 2>&1 &
sleep 3
printf '65536\n' > "$D/kci_scratch"; sleep 1
dmesg | grep kci_scratch | tail -1     # tpu_addr
A=0x...                                # from that line
printf '1\n' > "$D/kci_dma"
for c in 14 15 16; do
  python3 - "$A" "$c" <<'PY'
import struct, sys
a = int(sys.argv[1], 16); c = int(sys.argv[2])
open('/tmp/kci6.bin', 'wb').write(struct.pack('<QII', a, 65536, c))
PY
  tools/phone-ssh "cat > /tmp/kci6.bin" < /tmp/kci6.bin
  tools/phone-ssh "cat /tmp/kci6.bin > $D/kci_payload; \
    printf '6\n' > $D/kci_send; sleep 1; cat $D/kci_last; \
    dmesg | grep -iE 'setup|scratch|kci_send' | tail -5"
done
```

**Pass:** `kci_last 0` or a new setup line. **Stop:** a reset. **Rollback:**
reboot.

### R6: first inference

Delegate on a small TPU model in the chroot, compare with the CPU reference,
and record the model hash, tensors, `uname -r` and date. A real inference
writes `/var/lib/omamobile/tpu-setup-proven`.

## 5. Decisions and do-not-repeat

- **U440: the runtime's `0x1610cc` is a sync, not the firmware setup.** Do not
  re-derive it from `firmware_setup_done_`; that flag means "my command list is
  synced". `0x160df4` is a fatal-error formatter.
- **U427: never run the DBA factory from the preload constructor.** It holds
  `g_dl_mutex`; use `MODE=cthread` and `TPU_WAIT=1`.
- **U423: call init (`t[1]`) before the factory (`t[2]`).**
- **U428: `mailbox_attached` is not setup.**
- **One power-up, never `rmmod`/`insmod` `janeiro`** (U381/U382). Replace the
  module and reboot.
- **Do not retry** `entry[1]` (U405), the element-code sweep (U273), the
  KCI 15/16 payload sweeps (U376-U380), or KCI 6 with the already-refuted
  struct layouts (U266); G0b's shapes are new only because they are watched in
  the firmware log.
- **Code 6 is not closed:** U269/U272/U276 corrected the early reading; the
  uniform `3` was an invalid payload, and a mapped scratch changed the answer.
- **Slot B is marked (U416)**; still keep resets few and one change per boot.
- **The 50 % charge limit stays.** Stop the modem before every reboot.
- **Do not claim G0 passed.** U400 is a partial capture on a `user` build.
- **Do not use `tests/packages` as a TPU signal** (U401 is environmental).
- **Document every negative.** A refuted hypothesis is progress.
- **U451: do not call the DBA the setup producer.** Its runtime's `Setup` is
  the sync (U440); the `error_code=9` lines are the HAL's
  `file.cc:1506`/`VirtualDevice::Setup`. Do not run the DBA expecting a setup.
- **U451: do not hold the GXP map while a HAL creates its VD.** The GXP's
  `allocate_vd` owns VD 1; with the map held the HAL's create returns 2 before
  its sync, and its SIGTERM release reset the phone (U444 class).
- **U452: the app service's addService failure was the parcel ABI, not the
  domain.** The system servicemanager must load the system libbinder (`SYS_LP`)
  and the vendor one the vendor copy (`VSM_PRELOAD`); the app service, DBA,
  vendor service, Tachyon, power HAL and HAL now share `/dev/binder`. Do not
  run the app service as root on `/dev/vndbinder`, and do not start the vendor
  servicemanager without the vendor libbinder preload.
- **U452: do not read the HAL's status 2 as a missing binder service.** After
  U452 every service registers; the status 2 is the app-service/vendor-service/
  gxp create path.
- **U452: do not trust the old 0x14d9a24/0x14e0380 Ghidra addresses.** They are
  not function entries; `SetupFirmware` is `FUN_01432154` and its per-command
  sync is `FUN_014325b4` in the CP3A HAL, found from their log strings.
- **U453: the app service's `getEdgeTpuFd` is patched for bring-up, not
  committed.** Two 4-byte changes in the private
  `out/tpu-client/edgetpu_app_service.nocheck` (sha256 `96696acd...`): at
  `0x8414` the `IsCurrentAppAllowed` call `97ffff33` becomes `f9000bff`
  (`str xzr, [sp, #0x10]`, a null OK status) and at `0x841c` the status
  branch `b4000394` becomes `14000004` (`b 0x842c`, the open). The first
  attempted encoding `f90007ff` stores at `[sp, #8]`, leaves the status
  garbage and aborts the app service in `AStatus_delete`; use `f9000bff`.
  The original is `642bce25...`; keep it as `.642bce.orig`. Never commit the
  binary.
- **U453: the app service must stay on `/dev/binder` with the system
  libbinder.** A vendor-domain copy cannot link: the system `libsensor.so`
  imports `IPermissionController` from the system libbinder (U445).
- **U453: run the delegate with `TPU_LP="$SYS_LP"`.** The chain's services
  are on the system domain (U452); a vendor-first path makes the delegate
  look on `/dev/vndbinder` for `IEdgeTpuAppService` and fail with status 13.
  The system-first path is what lets its `getEdgeTpuFd` reach the app
  service and send the sync.
- **U453: copy `libnometrics.so` into `/system/lib64`.** The delegate's
  `DELEGATE_PRELOAD` names the system path; the stock chroot only ships
  `/vendor/lib64/libnometrics.so`. The chain copies it when absent.
- **U451: do not read the NNAPI wait as a HAL service failure.** The client
  waits for `IDevice/default`; the HAL's instance is `google-edgetpu`, and the
  chroot runs no system servicemanager.

- **Rev 78: `kci_send` cannot send a stock OPEN_DEVICE.** It leaves
  `dma.flags` 0; the stock command sets `BIT(mailbox_id)` and sends the
  8-byte `{mailbox_id, vcid, flags}` detail only when `vcid >= 0`. A code-9
  debugfs answer is not the open's answer.
- **Rev 78: the 51-entry table at `0x10001414` is the IRQ vector table, not
  the KCI code table.** Entry 0 is `0x100c6a88` (the IRQ dispatcher); entries
  38-44 are in the VII/KCI region but none contains a direct `+0x159` store.
  Do not call them the setup producers.
- **Rev 78: no direct `+0x159` writer exists in the analyzed image.** The
  remaining writer candidate is a struct copy of the KCI open detail at
  `this+0x155..0x15c` (`+0x159` = `first_open`). Measure the real open before
  another payload.

- **Rev 79: the real OPEN_DEVICE is not the producer.** The driver sends
  `mailbox_map 0x2 vcid 1 first 1` and the firmware returns 0; the gate
  remains. Do not test the open path again.
- **Rev 79: tracefs is `/sys/kernel/tracing` on this kernel**, not
  `/sys/kernel/debug/tracing`; the driver prints the OPEN_DEVICE args, so a
  kprobe is not needed for it.
- **Rev 80: KCI 6 is closed.** Class 0 and 14-16 all answer 14
  (UNAVAILABLE); `kci_result` is the payload echo, not the response. Do not
  send it again.

## 6. References

- [TPU-STATUS.md](TPU-STATUS.md): U440 at the top, the live status.
- [TPU-HISTORY.md](TPU-HISTORY.md): the full U-log.
- [TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md): the owner-gated capture.
- `prompt.md`: the handoff with commands, paths and the current state.
- `tools/tpu-hal-harness.c`: the in-process DBA harness (`cthread`, `dev`,
  `create`, `census`, `entry`).
- `tools/edgetpu-run.c`: the chroot runner (`TPU_WAIT=1` holds the process).
- `tools/tpu-tachyon-run`, `tools/tpu-chain-exec.sh`: the vendor chain.
- `tools/gxp-tpu-connect.c`: the raw GXP handshake (U228).
- `logs/tpu/fw/edgetpu-janeiro.fw`: the A17 firmware (private).
- `logs/tpu/ghidra/`: the raw-ARM and runtime Ghidra scripts and logs.
- `out/tpu-client/libdarwinn_dba_hal_runtime.so`: the DBA runtime (private).
- `/var/lib/omamobile-tpu/chroot`: the CP3A vendor chroot (private).
- `~/omamobile-kernel/wt-tpu-stable`, `out-tpu-stable`: the kernel and builds.
