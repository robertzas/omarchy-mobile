<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-15, rev 91): **the transport, the firmware load and the whole
userspace chain work; the firmware's one-time setup gate is closed and no model
has run. No inference is claimed.** Rev 85 corrects two rev-84 claims. Rev 90 restores it: the handler starts at **`0x100c16f0`**, exactly where the
vtable entry `0x100c16f1` points (`0x100c16f0 | 1`). `0x100c16f0` opens with
`push.w {r4-r8, sb, sl, fp, lr}` and `vpush {d8}`, and the bytes at
`0x100c16c0` are the previous function's tail — which is why Ghidra "could not
decompile" the entry it was given, and why rev 85 invented an interior pointer
where there is none. And `+0x159` **is**
set by firmware code — `0x100c1d12 strb r2, [r3]` with `r2 = 1`,
`r3 = this + 0x159`, at the end of that handler. The rev-84 "no store exists"
conclusion came from scanning instruction text for `#0x159`; the store is
`strb r2, [r3]` with `r3` materialised by `addw r3, r4, #0x159` three
instructions earlier.

The rest of rev 84 stands, and U464 now proves the main part of it: six
payloads — the A17 HAL's own command and our scratch payload in type 0, 1, 3
and 5 plus the rev-83 control — sent in **one group and one power-up**, all
answered `code 9`, and the firmware logged `type 0` six times. The gate is
firmware state; the payload's bytes do not select it.

Rev 87 retires that framing: **there is no command type to find.** The element's
`+10` is the request priority and `+12` is inert (U469/U470), so the header has
no type field left; the setup handler is slot 2 of a two-instance vtable of
Thumb code pointers (U471). The producer is therefore not an AP-side VII
command element at all — it is whatever invokes that slot, and the two identical
tables suggest an object built twice (its own init, or the other client
context). That is N1c, and it is offline work.

Rev 88 names the class and closes the last routes that did not need the oracle.
The two tables are `LowLevelDriverImpl`'s: all 26 slots resolve their own
strings to `low_level_driver_impl.cc/.h` (U472). Neither table's base, and none
of the four setup strings, occurs as a 4-byte word in the image; no `movw`/`movt`
pair builds either base and the only `adr` into the page misses both — GSA
relocates the image from the 4K header, so static xref work cannot find the
dispatcher and is finished. Patching the firmware is closed: the header's
`BodyHash` at 0x420 is present and `mobile_firmware_setup_buffer()`
authenticates whenever `gsa_dev` exists, so the unauthenticated NS branch is
unreachable. `+9` is closed in both directions (U458/U460).

Rev 89 proves the address mapping and restates the blocker. `0x100eedcc` is a
real pointer word and resolves to `vii_handler_layer.cc` at file 0xefdcc, so
`VA = 0x10000000 + file - 0x1000`; the setup-string addresses printed in
rev 87/88 were 0x1000 high (`0x100efefc` reads `' %lu.'`). The 213 pointer
words in `0x100ee000..0x100f0400` also show that values in
`0x100e5xxx..0x100e9xxx` are usually **interior string pointers**
(`0x100e8139` → `'sub_grap'`), not code, so no code-run detector may accept
that range without decoding its target. The 26-entry tables stand: their
targets decode as Thumb and reference `low_level_driver_impl` strings.

The captured producer's element is **byte-identical to ours**: `seq` 0, code 0
at `+8`, priority `0x0b` at `+10`, iova `0xffdff000`, size `0x80` (U220). No
element sweep can separate us from the producer, and none is worth a boot. The
payload is the obsolete pre-Tachyon `RequestAllocation` (root 0x14, vtable
size 10/18) that the firmware refuses; U188 sent exactly that blob through
KCI 6 and got `3` (`INVALID_ARGUMENT`); U187 sampled `+32..+47` too. The
producer that builds the message the firmware wants is the **Tachyon core**,
whose actor needs the vendor `gxp` driver and does not run on mainline
(U79-U81, U225). So the remaining work is the handler's payload schema (N6),
not another AP-side probe.

Rev 90 fixes the handler's address and records one honest limit. The handler the
vtable enters is **`0x100c16f0`** (a real `push.w {r4-r8,sb,sl,fp,lr}` prologue,
and `0x100c16f1` is that address with the Thumb bit); `0x100c16c0` is the
previous function's tail, so rev 85's "interior pointer" was wrong. §2.4, §3 and
§7 are corrected. The limit: the four setup strings demonstrably print at
runtime, yet no 4-byte word, no `movw`/`movt` pair under any condition code, and
no `adr`/`addw` into their page builds their address — while the handler's own
message (`0x100f008c`, `Only single scalar core context is supported`) *is*
built by `movw`/`movt`. So the four strings are referenced by a mechanism this
project has not found; they are **referenced, not unreferenced**, and the search
is incomplete rather than negative. Everything the AP can send is measured; N6a
is the only open offline lead.

Rev 91 kills the log oracle with a controlled experiment. U475 sent element
codes 0-24 (one group, one power-up) with the code set **in-process**, and the
driver's own `vii-elem` dump proves each one reached the firmware (`+8` = 0..24,
`+10` = 11). Every submission answered `code 9`, and the firmware logged
`Setup is not done yet received a command of type 0` **for every code**. So the
element's `+8` is not the gate's `type`, the `%d` is a constant placeholder, and
no field can ever be identified by watching that line. U76's reading ("the type
is the element's code") is refuted; the log is demoted to what it always
delivered — one bit, gate or not.

**Rev 86 adds three measured negatives and one measured fact.** The flatbuffer
union type does not select the command: types 1-48 all answer `code 9` (U466).
The element's `+12` word does not either: 0-200 all answer `code 9` once the
response is read correctly, and the earlier "153 changed responses" was the
tool comparing a whole 32-bit word against a `u16` code plus reserved padding,
not a firmware event (U467). The kernel's parsed `ImageConfig` is now readable
from `/sys/kernel/debug/edgetpu/janeiro/image_config` and confirms the three
secure mappings **plus one non-secure mapping the plan had not accounted for**:
18 MB at TPU `0x12000000`, 1:1 with physical `0x12000000` (U468). That region
is the next thing to compare the setup's global scratch against, and the next
payload must name it.

Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, slot B (marked
successful, U416). CP3A firmware `b7dc1f6a…` (1,039,168 B, sha256
`7ea9100f…`), CP3A HAL (33,448,672 B). On the charger at the owner's 50 %
limit. `omamobile-tpu.service` is active and holds the boot's power-up; a
manual client must mask it and reboot (§6 R2).

## 0. How this plan runs

- **One change per boot.** Name the result before the next boot.
- **One TPU power-up per boot.** The first `/dev/edgetpu` opener powers the
  island; a second open wedges the PSM (U381). The boot unit is the first
  opener, so a manual experiment masks it, reboots and `modprobe janeiro`
  (U463, §6 R2).
- **The node's major is dynamic.** U464 saw `501,0`; earlier boots saw
  `505,0`. Never hardcode it — wait for `/dev/janeiro` from devtmpfs.
- **The firmware's log is the oracle.** A refused VII command prints
  `Setup is not done yet received a command of type 0`. A setup attempt that
  reaches the handler prints one of the three other lines in §4.2 (`Setup is
  already done…`, `No global scratches…`, `Global scratch is too small…`).
  `mailbox_attached`, `viiq` and a KCI return of 0 are transport facts.
- **Evidence, not narrative.** Every claim names a U-record, a file line or a
  command output. Logs are in `logs/tpu/` (gitignored, private).
- **No blind sweeps.** Element codes, `+10`, `+12`, KCI 6/15/16, the scalar
  sweeps and the flatbuffer-shape sweep are exhausted (U273-U277, U375-U380,
  U455, U464). A new attempt needs a measured string, a caller and a bounded
  hypothesis.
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
mainline drivers/edgetpu (janeiro.ko) -- loads the firmware; sends no setup
        |  /dev/janeiro, /dev/edgetpu link
        v
GSA / Trusty loads the A32; firmware edgetpu-janeiro.fw
        v
Janeiro TPU (gs201), one power-up per boot
```

| Stack | What it does now |
| --- | --- |
| CP3A HAL `libdarwinn_hal.so` | creates a group, finalizes, sends the runtime's type-5 sync, gets the gate |
| DBA runtime `libdarwinn_dba_hal_runtime.so` | same per-cluster sync |
| TFLite delegate (system binder, `TPU_LP=$SYS_LP`) | gets the fd through the patched app service, sends the same sync, gets the gate |
| Tachyon / GXP | chain up; the cheetah A17 core's `createSession` is a stub (U443) |
| `edgetpu-run` (ours) | the only producer that can send arbitrary elements and payloads (`seq` mode) |

## 2. Verified facts

### 2.1 Transport

- The CP3A firmware loads through GSA/Trusty and powers up on our kernel:
  `power-up ok: … GSA state=2`, `loaded prod firmware (1.0 925724637)`,
  KCI 11 → 0, `fw_info=b7dc1f6a…` (U407, U464).
- `EDGETPU_CREATE_GROUP` (`0x4014ed06`), event registration (`0x4008ed05`) and
  finalize (`0xed08`) return 0; `OPEN_DEVICE ret 0`, `mailbox_attached 1`
  (U404, U408, U428).
- The stock HAL, delegate and DBA run in the chroot; `/dev` must be
  bind-mounted and `/dev/edgetpu` must point at `janeiro`.
- The real OPEN_DEVICE is sent correctly (`mailbox_map 0x2 priv 1 vcid 1
  first 1 state_ret 0`) and does not open the gate (U456).

### 2.2 The gate

- Every ordinary VII command is refused before dispatch with
  `Setup is not done yet received a command of type 0` (KCI 9 /
  `FAILED_PRECONDITION`): ours, the HAL's, the delegate's and the DBA's.
- The gate reads the payload first: an unmapped payload iova is a firmware
  Data Abort and reload (U455), so an unmapped iova is never a probe.
- The `%d` is **not** the payload's union type. U464 sent six payloads in one
  power-up — `hal-sync.bin` (the HAL's genuine type-5 command) and our scratch
  payload in types 0, 1, 3 and 5 in the HAL's layout, plus the rev-83 control —
  and the firmware logged `type 0` for all six, each answering `code 9`,
  `retval 0`. The element's `+12` word does not change it either (U460/U461),
  and neither does the element's **code**: U475 sent 0-24 in one group with the
  driver's `vii-elem` dump proving all 25 arrived, and every one logged
  `type 0`. The `%d` is a constant, not a field.
- The response's `retval` is 0 for the gate. `0x14140000` is bytes 12-15 of
  `struct edgetpu_vii_response_element`, i.e. the six `reserved` bytes;
  `0xf000009` was a stale padding word. Never read padding as a status.

### 2.3 The setup payload

`tools/tpu-setup-payload.py` writes the A17 HAL builder's layout: root table,
13-slot setup table, field 2 a vector of 16-byte `{addr, size}` scratch
entries, field 3 a vector of 64-byte resources. `out/tpu/setup-t1-vec.bin`
(sha256 `43fd05ec…`) has the length at 156 and the entries at 160. The three
ranges are **exactly** the firmware image's `ImageConfig` mappings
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
| `0x100c16f0` | **the setup handler's entry** (`push.w {r4-r8,sb,sl,fp,lr}` then `vpush {d8}`; the vtable's `0x100c16f1` is this address with the Thumb bit). Readings below use this entry. |
| `0x100c1d12` | **the only setter**: `strb r2, [r3]` with `r2 = 1`, `r3 = this + 0x159` |
| `0x100c1c8a` | if `+0x158` (setup mode): production check, then `bl 0x100be104` (the work), `0x100bd45c`, `0x100baa30`, `0x100c15d0`, then `vtable[0xb0](this, 1)` |
| `0x100c1ce2` | if `+0x3c > 1`: notify `[this+0x1f0]` `vtable+0x24` with `r1 = 0x16`, arg `{0x100bccd9, this}`; if it returns 0, set `+0x159` |
| `0x100bd9b8` | the gate consumer: `+0x159 == 0` → log `Setup is not done yet … type %d` and return 9; else clear `+0x159` and run the scratch install |
| `0x100bd614` | the setup completion: `+0x158 = 0`; if `+0xd0 == 3` → `+0xd0 = 0` and return; if `+0x159` → the scratch path (list at `[this+0x214]+0x148`, a virtual `+0xc` must return 14..16, then a virtual `+0x14` maps it) |
| `0x100bccd4` | the three-step executor: lock `this+0xd4`; if `+0x158 != 0` and `+0xd0 != 3` → `vtable+0xc0`, then `0x100bbd88`, `0x100bc268`, `0x100bc304`, each `(this, +0xd0)` |
| `0x100b9c20` | the object's constructor: `memset(this, 0, 0x2f8)` |

Readings, all from the disassembly:

- `+0x158` is **setup mode** ("a setup batch is in progress"), `+0xd0` is the
  **step index** (0..2; 3 means done and is reset to 0), `+0x3c` is the step
  count, and `+0x159` is **setup complete**. The object is 0x2f8 bytes.
- The strings, by their real addresses (U472): file 0xefefc is linked
  `0x100eeefc` (`Setup is not done yet received a command of type %d.`), file
  0xf00ac is `0x100ef0ac` (`Global scratch is too small to for fallback array
  allocator, %u bytes needed.`), file 0xf00fc is `0x100ef0fc` (`Setup is already
  done, yet received another setup command.`) and file 0xf0138 is `0x100ef138`
  (`No global scratches were provided in setup command.`). The last three are
  only reachable from a command that reaches the handler, so they are the pass
  signal to look for. **None of the four occurs as a 4-byte word in the image,
  in either address view** — nor does either vtable base (U471/U472). The
  loader relocates the image, so literal, string and `adr`/`movw` xref scans
  cannot find a reference; byte scans for this question are exhausted.
- The handler compares three vtable slots against fixed addresses
  (`0x100b882d`, `0x100b883d`, `0x100b884d`) and skips the call when they are
  equal. The pattern at `0x100b9c7a` is `cmp`/`bne`/`bx r2` with `r1 = 0`: the
  three addresses are the **default (no-op) implementations**, and the code
  calls the override only when it differs. That is the ordinary optional-hook
  idiom, not a test double.
- No `bl` in the image targets `0x100c16c0`, `0x100bd614`, `0x100bccd4` or
  `0x100b9c20`: the entire path is reached through vtables only. The command
  type is therefore delivered by a table index, and the index has to be read
  out of the dispatcher (§5 N1b), not guessed.

### 2.6 The kernel's parsed `ImageConfig` (U468, measured on the phone)

`/sys/kernel/debug/edgetpu/janeiro/image_config` (read-only, added this round)
prints what the driver parsed from the firmware header:

```
version=1 privilege=1 mappings=3 ns_mappings=1
carveout=0x93000000 firmware=0x93000000 size=0xfd000
remap=0x93200000..0xe00000
map[0] virt=0x10000000 phys=0x93000000 size=0x1000000
map[1] virt=0x11000000 phys=0x18290000 size=0x10000
map[2] virt=0x11010000 phys=0x1cc00000 size=0x10000
ns[0] cfg=0x12000012 addr=0x12000000 size=0x1200000
```

The three secure maps match §2.3 exactly, so the payload's scratch vector names
the right regions at the right sizes, and `privilege_level` is 1 (TZ): the GSA
maps those three and the AP maps none of them. The new fact is `ns[0]`: **one
non-secure mapping, 18 MB at TPU `0x12000000`, 1:1 with physical
`0x12000000`**, installed in the non-secure context. The hypothesis this
raises, and the next thing to check, is that the firmware's **global scratch**
is this region rather than one of the three secure mappings — in which case the
scratch vector in the setup payload (`0x10000000`/16 MB, `0x11000000`/64 KB,
`0x11010000`/64 KB) is the wrong list even though every entry is a real
mapping. `tools/tpu-setup-payload.py` must grow a mode that names
`0x12000000`/`0x1200000` before the next setup attempt.

## 3. Refuted (do not repeat)

- **The element `+12` is the command type.** U461/U462/U464: the `+12=1`
  element and the HAL's genuine command both gate as `type 0`. U467 swept
  0-200 and every one answered `code 9`.
- **The flatbuffer union type selects the command.** U466 sent types 1-48 in
  the HAL's exact layout; every one answered `code 9`. The gate runs before the
  dispatcher, so no payload byte can pick a handler.
- **`0x14140000` is a setup error.** It is response padding; `retval` is 0.
- **KCI 6 is the setup channel.** Zero, 16/4096-byte, descriptor and
  class-14/15/16 payloads answer 14 (`UNAVAILABLE`) (U441, U457).
- **The KCI OPEN_DEVICE sets the setup flag.** `first_open=1` accepted; the
  gate stays (U456).
- **The DBA service or the runtime's `Setup` sends the setup.** Both send the
  same per-cluster sync (U440, U451).
- **The A17 Tachyon core produces it.** `createSession` is a stub (U443).
- **The app-service permission blocks the delegate.** Patched; the delegate
  reaches the firmware and gates (U453).
- **The element `+10` byte, the element code, or the flatbuffer shape selects
  setup.** All swept; U464 closes the payload-type class of hypotheses. U475
  closes the code with a positive control the earlier sweeps lacked: 25
distinct
  codes arrived (proved by the driver's dump) and the log never changed.
- **`adopt_running_fw` keeps a pre-Linux setup.** GSA reports state 0 at probe
  (U236/U237).
- **The setter does not exist.** Wrong (rev 84): it is `0x100c1d12`.
- **The handler starts at `0x100c16f0`.** Wrong (rev 84): it starts at
  `0x100c16c0`; `0x100c16f0` is inside the body.
- **Patching the firmware to open the gate.** `mobile_firmware_setup_buffer()`
  calls `mobile_firmware_gsa_authenticate()` whenever `etmdev->gsa_dev` exists
  (`mobile-firmware.c:421`), and the unauthenticated branch is the `else if
  (privilege_level == FW_PRIV_LEVEL_NS)` — unreachable on a phone with GSA. The
  header's `sig`/`pub`/`BodyHash` would reject an edited body too.
  `privilege_level` sits at file 0x580 and reads 1 (TZ). Closed; do not spend a
  boot on it.
- **`+10` carries the command type.** `make_elem` writes the command as a
  **u16 at +8** and the priority as a `u8` at +10 (tools/edgetpu-run.c:1382), so
  every "element code" sweep (U273-U277, and `seq` with code 1) moved `+8` only.
  That is not a new lead: `+9` was varied once (U460's code 256, `+9 = 1`) and a
  nonzero `+9` is rejected earlier by the reserved-field check (U458,
  `0x14140000`), so the header's last byte is closed in both directions. A
  `t9sweep` was written and removed unshipped — do not re-add it.

## 4. The open question, and the two ways to answer it

The gate refuses ordinary commands while `+0x159` is 0. The handler that sets
`+0x159` is `0x100c16c0` and no `bl` reaches it, so it is dispatched by a
vtable slot. The missing datum is the mapping **command type → that slot**.

- **N1b (offline) is closed by U471/U472.** The tables that hold
  `0x100c16f1` are `0x100e4408` and `0x100e44dc` (not the rev-84 pairs), both 26
  entries of Thumb code pointers, the class is `LowLevelDriverImpl`, and **no
  static reference to either base exists** — no word, no `movw`/`movt` pair, no
  `adr`. GSA relocates the image, so an xref scan cannot find the dispatcher;
  this is why U57 and every later literal scan came back empty. Do not re-run
  them.
- **No AP-side sweep is left.** `+8` (code, 0..24), `+9` (U460, and nonzero is
  rejected by the reserved-field check), `+10` (priority, U469), `+12` (U470),
  the union type (U466), the payload (U455) and the flatbuffer shape (U464) are
  all measured. The remaining ways to the gate are the stock oracle (N5) or a
  field the driver does not expose in the 48-byte element.
- **N5 (owner-gated): the stock oracle.** Capture the exact bytes stock's HAL
  sends first (TPU-STOCK-ORACLE.md). This settles it without inference and is
  still the fallback if N1b does not converge.

N3 (the kernel's parsed `ImageConfig`) stays worth one boot: if the parse is
shifted, the firmware's mappings are wrong even though its code runs, and the
scratch install would fail after the gate opens. It is now second in line.

## 4b. The producer, restated (rev 89)

Everything AP-side has been compared with the real producer, byte for byte:

| Fact | Evidence |
| --- | --- |
| the producer's element is code 0, prio `0x0b`, iova `0xffdff000`, size `0x80` — identical to `seq`'s element | U220, `vii-elem: … 000b0000 … ffdff000 … 00000080` |
| its payload is a 128-byte `RequestAllocation` (root `0x14`, vtable 10, table 18, fields 48/5/6) | U186/U187 |
| the firmware refuses it: `error_code=9`, no handler line | U187, U188 |
| the same 128 bytes through KCI 6 answer `3` (`INVALID_ARGUMENT`) | U188 |
| the A17 HAL's `SetupFirmware` and the delegate both send that obsolete message | U79, U80 |
| the Tachyon core's actor, which builds the message the firmware wants, needs the vendor `gxp` driver | U65, U79-U81 |
| with the vendor `gxp` loaded and core 0 alive, the gate still holds | U225 |

So two routes exist, and only one is open offline:

- **A (tried, blocked):** the vendor GXP path. The U186/U187 runbooks took it as
  far as `Core 0 is alive!` and `OPEN_DEVICE ret 0`, and the gate still held;
  one run reset the phone (U219). It stays recorded, not recommended.
- **B (open, offline): N6, the handler's payload schema.** The handler
  `0x100c16c0` is a `LowLevelDriverImpl` method and it does parse the payload:
  its pass lines are about the scratch list, and the completion at `0x100bd614`
  walks a scratch list at `[this+0x214]+0x148`, requires a virtual `+0xc` to
  return 14..16, then maps it with `+0x14`. Recover that schema from the code
  and build the message by hand.

**N6a (offline).** Disassemble `0x100c16c0` and follow the payload pointer: the
load of the element's iova, the flatbuffer verification, each field offset it
reads, the vector length check and the size check behind `Global scratch is too
small to for fallback array allocator, %u bytes needed.`. Record the schema as a
field table (offset, type, meaning, required). Pass: a builder that reproduces
the handler's expected message. Stop: if the parse is in a callee that the
image does not contain, record which and stop.

**N6b (one boot).** Send that message with the producer's exact element (code
0, priority 11). Pass: one of the three handler lines, or no gate line. Then N4
(the HAL's sync in the same boot) and G1.

## 5. Program

| # | Step | Signal that it passed |
| --- | --- | --- |
| N1a | Offline: the handler, the setter, the state machine | **done, U465**: entry `0x100c16c0`, setter `0x100c1d12`, flags and step index named |
| N1b | Offline: the dispatcher's table index and type constant | **closed, U471/U472**: no static reference exists (GSA relocates the image) |
| N2 | One boot: send that type, alone, with the scratch payload | one of the three handler lines in §2.4, not the gate |
| N3 | Offline build + one boot: the kernel's parsed `ImageConfig` | **done, U468**: three secure maps match; one 18 MB NS map found |
| N3b | One boot: the scratch vector naming `0x12000000`/18 MB | a handler line rather than the gate, once N1b's type is known |
| N4 | One boot: the setup followed by the HAL's sync | no gate line; VII accepted |
| N5 | Owner-gated stock oracle | the exact setup bytes stock sends (**fallback**; U220 makes it less necessary) |
| N6a | Offline: the handler's payload schema | a field table the builder reproduces |
| N6b | One boot: the schema-built message with the producer's element | a handler pass line, not the gate |
| G1 | After setup: register a graph and invoke | no gate; VII accepted |
| G2 | First inference | model output matches the CPU reference |
| G3 | Product path | `omamobile-tpu --selftest` exits 0; package ships |

### N1b: the dispatcher (offline, next)

1. Scan for `ldr rX, [pc, #N]` literal words in `0x100e5300..0x100e5700`; the
   hit's address tells which function references a table.
2. Disassemble those functions and find the index: the table load is usually
   `ldr r3, [base, rIdx, lsl #2]`, with `rIdx` bounded by a count and compared
   against a small constant.
3. Cross-check with the gate: `0x100bd9b8` is called with the type in `r1`
   (`0x100d4d78(…, type, …)`), so its caller has the type in a register — the
   same caller indexes the table.
4. **Pass:** a numeric type. **Stop:** if the table is built at load from a
   descriptor, record the descriptor's address and go to N5.

### N1c: who invokes slot 2 (offline, next)

U471 found the table. Its base is materialised **PC-relatively**: neither base
(`0x100e4408`, `0x100e44dc`) nor their `0x93` physical forms occurs as a 4-byte
word anywhere in the image, and a decode of every `movw`/`movt` site (642 and
599) found no pair for either. So the constructor is `adr` / `add rX, pc, #imm`,
or the pointer arrives in a register from a caller.

1. Scan for Thumb `add rX, pc, #imm` (`0xA000..0xA7FF`, target = `(pc & ~3) + 4
   + imm*4`) and ARM `add rX, pc, #imm` (`0xE28F0xxx`) whose target lands in
   `0x100e4408..0x100e44f0`. Each hit's function is a constructor candidate.
2. In Ghidra, take the data xrefs to `0x100e4408 + 8` (slot 2) and to
   `0x100e44dc + 8`: the code that stores either base into an object is the
   constructor, and its callers are the producers.
3. **Pass:** a code address that installs one of the two bases. The object it
   builds is the one whose `+0x159` byte gates commands (rev 85); its caller is
   the setup initiator. **Stop:** if the only reference is a loader copy, record
   the copy source and treat it as N5.

**H1 (to check, not assumed):** a class with exactly two instances and an
identical 26-slot layout looks like one object per client context. If so, the
setup may arrive on the *other* context than the one our client uses, which
would make the AP-side search hopeless by construction and would point at the
secure/NS split in `image_config` (`privilege=1`, `ns[0]` at `0x12000000`). Test
it by checking which vtable instance is installed for a client created with a
non-secure mailbox, if the driver can create one.

### N2: the first typed setup attempt (one boot)

Use §6 R2, then send the N1b type with `setup-hal-t1.bin` (the payload whose
scratch ranges are verified). **Pass:** the firmware prints
`Setup is already done…`, `No global scratches…` or `Global scratch is too
small…`, or no gate line at all. **Stop:** a Data Abort, a reset, or the door
stopping. **Rollback:** reboot; the island re-powers at the next first open.
Then N4: the same boot, the HAL's sync after the setup, expecting VII to be
accepted instead of `FAILED_PRECONDITION`.

### N3: the kernel's `ImageConfig`

A read-only debugfs file that prints `privilege_level`, `num_iommu_mapping`
and each `{tpu_addr, size, phys}` the driver parsed (`CONFIG_TO_SIZE`), compared
with §2.3. One kernel build; the phone only sees a new module and a reboot.

### N5 and G1-G3

N5 is the owner-gated oracle (TPU-STOCK-ORACLE.md): it needs a debuggable stock
build or a second phone, and the 2026-11-14 attempt was a `user` build with no
adb root. G1: with the setup accepted, the delegate's sync must stop gating;
register a small graph and read `viiq`. G2: a real TPU-compiled model through
the delegate, compared with the CPU reference; only then write
`/var/lib/omamobile/tpu-setup-proven`. G3: `omamobile-tpu --selftest`, the
package test, `TPU-STATUS.md`/`TPU-HISTORY.md`/`prompt.md`, the package version
and `docs/DEVICES.md`; `tools/pr-check`; no identifiers or vendor blobs.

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

### R2: the experiment precondition (U463 — read this before any boot test)

`omamobile-tpu.service` is the **only** loader of `janeiro` (blacklisted in
`vendor/modprobe.d/omamobile-tpu.conf`) and its `tpu-hold` owns the boot's
single power-up. A manual client must therefore be the first opener:

```sh
tools/phone-ssh 'systemctl stop omamobile-tpu; systemctl mask omamobile-tpu'
tools/phone-ssh 'sync; systemctl reboot'
# after the reboot, load the driver by hand and wait for the node:
tools/phone-ssh 'modprobe janeiro; i=0; while [ ! -e /dev/janeiro ] && [ $i -lt 40 ]; do sleep 0.5; i=$((i+1)); done; ls -l /dev/janeiro'
# then the chroot view:
tools/phone-ssh 'R=/var/lib/omamobile-tpu/chroot; mountpoint -q $R/dev || mount --bind /dev $R/dev; ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro /dev/edgetpu-soc; ln -sfn janeiro $R/dev/edgetpu; ln -sfn janeiro $R/dev/edgetpu-soc'
```

After the experiment: `systemctl unmask omamobile-tpu; systemctl start
omamobile-tpu`. A hand `mknod` without `modprobe` gives a node with no driver:
the open returns a fd, then `wakelock` and `create_group` return -1 (U463).
Do not read that as a firmware failure.

### R3: the `seq` sweep (one boot, R2 done) — as executed in U464

```sh
R=/var/lib/omamobile-tpu/chroot; export R   # tpu-exec.py reads R
TPU_TIMEOUT=40 \
PRELOAD="/system/lib64/libnosid.so /system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so" \
TPU_UID=0 TPU_GID=0 \
  /root/tpu-exec.py run /vendor/bin/edgetpu-run-seq seq \
  /vendor/etc/hal-sync.bin /vendor/etc/setup-hal-t0.bin \
  /vendor/etc/setup-hal-t1.bin /vendor/etc/setup-hal-t3.bin \
  /vendor/etc/setup-hal-t5.bin /vendor/etc/setup-t1-vec.bin
dmesg | grep -aE 'vii-elem|vii-payload iova|Setup is not done|No global|too small|already done' | tail -40
```

Observed (U464): `fd 3`, `wakelock -> 0`, `create_group -> 0`, `finalize -> 0`,
six `map_buffer -> 0`, six elements, six responses `code 9`, `retval 0`, six
gate lines `type 0`, one `power-up ok`. The `vii-elem` dumps come from a
kworker and can appear after the responses; read the response lines for the
result and the dump lines for the mapping.

`tpu-exec.py` takes the mode word and then the files: `... edgetpu-run-seq seq
FILE...`. Without `seq` the binary falls through to its HAL path and reports
`create device status: 13` (U463). `tpu-exec.py` rebuilds the environment from
its own knob list, so `SEQ_CODE`, `SEQ_T10`, `TYPE12` and `SEQ_HOLD` do not
reach the target; the defaults (code 1, `+10` 0x0b, `+12` 0, hold 3 s) are what
runs. Add them to its list before relying on them.

### R4: Ghidra (laptop)

```sh
/opt/ghidra/support/analyzeHeadless /tmp/ghidra-tpu proj \
  -import logs/tpu/fw/edgetpu-janeiro.fw -processor ARM:LE:32:v7 \
  -scriptPath logs/tpu/ghidra -postScript DumpSetupHandler2.java
```

Use **`0x100c16c0`** as the entry and `0x100c16c0..0x100c1d50` as the range.
Capstone is faster for the "which instruction touches offset X" questions and
is what found the setter.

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
  sweep: U464 closed it with six payloads in one power-up, U466 with 48 union
  types, and U467 with `+12` 0-200.
- **Do not compare a whole response word against a code.**
  `struct edgetpu_vii_response_element` is `{u64 seq; u16 code; u8 reserved[6];
  u64 retval}`; the high half of word 2 and word 3 are padding the firmware
  does not clear. Compare `word2 & 0xffff` (U467).
- **Do not build the module in the arm64 container with the cached clang.**
  `~/.cache/omamobile/toolchain/clang-r596125/bin/clang-22` is x86-64; the
  arm64 image cannot exec it. Build natively: `PATH=$CL/bin make ARCH=arm64
  LLVM=1 O=$KOUT M=drivers/edgetpu modules` (U468).
- **Do not take `0x100c16c0` as the handler's entry.** It is the previous
  function's tail; the entry is `0x100c16f0`, which the vtable's `0x100c16f1`
  names exactly (rev 85 was wrong, rev 90 restores it).
- **Do not scan instruction text for `#0x159` to find the setter.** It is
  `strb r2, [r3]` with the address built by `addw`. Scan for the `addw` and
  read the next few instructions.
- **Do not run a manual client while `omamobile-tpu.service` is active**; mask,
  reboot, `modprobe janeiro` (U463).
- **Do not `mknod` the TPU node instead of loading the module** (U463).
- **Do not hardcode the node's major.** It was 505 on one boot and 501 on
  another (U464).
- **Do not pass the payload files without the mode word.** `... seq FILE...`.
- **Do not retry** the element-code sweep, the KCI 6 class sweep, KCI 15/16,
  the `first_open` hypothesis, or the DBA/HAL/Tachyon setup producers.
- **Do not sweep the element's `+10` or `+12`.** U469: `+10` is the request's
  **priority** (valid 0-15; the firmware logs `Invalid priority` for 16-199 and
  accepts 201 as `INVALID_ARGUMENT` before the gate), not a type. U470: stock's
  `+12 = 0x35614856` is inert before dispatch; all six variants answer `code 9`.
  The header has no type field left to try.
- **Do not sweep the element's `+9`.** U460 sent code 256 (`+9 = 1`) and it
  answered the gate; U458 showed nonzero `+9` is rejected earlier by the
  reserved-field check (`0x14140000`). A `t9sweep` existed briefly and was
  removed unshipped.
- **Do not patch the firmware.** The header's `BodyHash` is present at 0x420,
  and the driver authenticates whenever `gsa_dev` exists, so the unauthenticated
  non-secure branch cannot be reached on this phone.
- **Do not run another static xref scan of the firmware.** No table base and no
  setup string occurs as a 4-byte word, no `movw`/`movt` pair builds one, and
  the image is relocated by GSA. U471/U472 closed this; the scans are wasted
  work.
- **Do not sweep element headers again.** The real producer's element is code 0,
  priority `0x0b`, iova `0xffdff000`, size `0x80` — byte-identical to ours
  (U220). Nothing in the 48 bytes separates us from it.
- **Do not expect the A17 HAL or the delegate to send the right setup.** Both
  send the obsolete 128-byte `RequestAllocation` (U79/U80), and KCI 6 with that
  blob answers `3` (U188).
- **Do not treat `0x100e5xxx..0x100e9xxx` words as code pointers.** They are
  mostly interior string pointers (`0x100e8139` → `'sub_grap'`); the mapping is
  `VA = 0x10000000 + file - 0x1000`, proven by `0x100eedcc` →
  `'vii_handler_layer.cc'` at file 0xefdcc.
- **Do not re-run the GXP-only boot expecting setup.** With the vendor `gxp`
  loaded and `Core 0 is alive!`, the gate held (U225), and one such run reset
  the phone (U219).
- **Do not call the four setup strings unreferenced.** They print at runtime.
  No word, `movw`/`movt` pair (any condition) or `adr`/`addw` builds their
  address, while the handler's own message is built by `movw`/`movt`, so the
  mechanism is unknown, not absent. The search is incomplete; say so.
- **Do not use the gate's `type %d` as an oracle, and do not sweep the element
  code again.** U475 sent codes 0-24 with the driver's own dump proving they
  arrived; the firmware printed `type 0` for all 25. The `%d` is a constant.
- **Do not claim G0 passed.** U400 is a partial capture on a `user` build.
- **Do not use `tests/packages` as a TPU signal** (U401 is environmental).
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
- `tools/edgetpu-run.c` (`mapped`, `seq`), `tools/tpu-setup-payload.py`
  (`--hal-layout`), `tools/tpu-fwsetup.sh`, `tools/tpu-exec.py`.
- `tools/tpu-hal-harness.c`, the in-process DBA harness; `tools/tpu-tachyon-run`,
  `tools/tpu-chain-exec.sh`, the vendor chain.
- `logs/tpu/fw/edgetpu-janeiro.fw` (private), `logs/tpu/handler_asm.txt`,
  `logs/tpu/ghidra/`.
- `~/omamobile-kernel/wt-tpu-stable`, `out-tpu-stable`: the kernel and builds.
- `/var/lib/omamobile-tpu/chroot`: the CP3A vendor chroot (private).
