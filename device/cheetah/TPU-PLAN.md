<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

Status (2026-11-14, rev 60): **the transport is alive and the stock HAL now
reaches VII device creation; the one-time firmware setup is still the wall.**
Kernel `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty` (`kernel-2026.11.13` +
the TPU series + a read-only `viiq` debugfs), slot B, CP3A
`edgetpu-janeiro.fw`, `omamobile-tpu --gate` -> `ok` with
`fw_info=5ea287640000000003000000cf532c20`, `spent:false`,
`setup_proven:false`. U404: with `/dev/edgetpu` present in the vendor chroot,
the stock HAL's `entry[3]` creates a real VII group (`vcid=0 context=1`, 24 KiB
cmdq / 12 KiB rspq) and its first command is still the type-0 element the gate
refuses. No model has run and no inference is claimed. The 50% charge limit is
active. Rev 50 is archived in [TPU-HISTORY.md](TPU-HISTORY.md); this revision
is the compact forward plan and keeps the evidence ledger.

## 0. How this plan runs

- **One change per boot.** A new payload, element, firmware, module or HAL entry
  is tested alone. Two new things that fail together tell nothing.
- **One TPU power-up per boot.** The first `/dev/edgetpu` opener powers the
  island; after it closes, a second open wedges the PSM (U54, U381). A device
  test ends in a reboot, not a second client.
- **The firmware's own log is the oracle.** A VII attempt is answered by the
  setup gate (`Setup is not done yet ... type 0`, `0xf000009`) or by a different
  line. A different line is the signal; a KCI answer alone is not.
- **Evidence, not narrative.** Every claim names a U-record, file line or
  command output.
- **No blind sweeps.** A new code, offset or payload needs a measured fact, a
  bounded set and a stated hypothesis.
- **Owner gates are unchanged** (AGENTS.md §1): slot A, `--set-active`, every
  flash, every reboot, and any bootloader/radio/`devinfo`/`persist`/`efs*`/
  `modem*`/`vbmeta` write are per-step human gates. A `push` is a reboot and
  needs the modem stopped first.
- **Containment.** Userspace experiments run in the vendor chroot as their own
  process; a 3 s alarm (or an outer `timeout`) bounds every call that can hang.
  The chroot has `/dev` bind-mounted and `/dev/edgetpu -> janeiro`.

## 1. Target and architecture

The goal is a real model running on the Pixel 7 Pro's Edge TPU under Omarchy
Mobile, then a product path (`omamobile-tpu`) that can prove it and a package
that ships it.

```
userspace model (TFLite/Edge TPU delegate or stock HAL)
        |
        |  VII: create group, map buffers, register graph, invoke
        v
mainline drivers/edgetpu  (janeiro.ko)
        |  /dev/janeiro (505:0), /dev/edgetpu -> janeiro
        |  VII command/response queues, KCI host commands
        v
GSA / Trusty loads and starts the A32; firmware edgetpu-janeiro.fw
        |
        v
Janeiro TPU (gs201), one power-up per boot
```

The stock stack on slot A is the oracle: `libdarwinn_hal.so` (36 MB, A17) plus
`libedgetpu_util.so` and the AIDL service. The vendor chroot reproduces it
under our kernel. The delegate (`DarwinnDelegate_*` / `libedgetpu_util.so`)
uses VII; the HAL's `entry[1]`/`entry[3]` path is the AIDL service's.

The 48-byte VII element and its field map are settled (U328). The `viiq` show
reads 32-byte queue slots, so its first line is not the whole element; the
first command's bytes are captured in U404, but the full 48-byte payload and
the response queue still need a clean capture.

## 2. What is proven and what is not

### Proven

- **The TPU is alive on the stable base.** The CP3A firmware loads, the GSA
  starts the A32, KCI 11 answers with `fw_info=5ea28764...`, and the boot gate
  is green (U402). The earlier dark boot was the missing `updates/` firmware,
  not a hardware failure (U401).
- **The mainline driver's VII path creates a group.** `EDGETPU_CREATE_GROUP`
  (`0x4014ed06`), event registration (`0x4008ed05`) and finalize (`0xed08`)
  all return 0; the driver logs `OPEN_DEVICE ret 0` and
  `finalize: mailbox_attached 1 context 1` (U404).
- **The stock HAL is reachable in the chroot.** `GetDarwinnHalFunctions`
  returns a version-4 table; entries [1]..[20] resolve against the 36 MB
  library; `entry[3]` with `{1,1,"/dev/edgetpu",0,-1}` is the AIDL device
  creation path (U403/U404).
- **The chroot needs its own device view.** The stock HAL opens
  `/dev/edgetpu`; without the `/dev` bind mount it fails with "No such file or
  directory" and `entry[3]` returns 2 (U404). This was the whole
  "cannot open hal" confusion: the old 11,824-byte harness predates the `hal`
  mode and treats `hal` as a model name (U403).
- **`viiq` is a live oracle.** It shows the group and its command queue while
  the client is alive. After the client exits the group is gone, so a later
  read is empty by design (U404).

### Open / not proven

- **D1: the firmware's one-time setup.** Every VII command before setup is
  refused with `Setup is not done yet ... type 0` (`0xf000009`). The U404
  group's first command is exactly such a type-0 element. The setup producer
  is not the delegate and not the mainline driver's firmware loader (U365);
  it is in the vendor HAL/service path (U367).
- **The HAL's `entry[1]`.** It hung before the `/dev` fix with no KCI traffic;
  it has not been retried with `/dev` present. This is the next experiment.
- **The `0x6487a25e` word.** The first word of the HAL's VII command is the
  A14 build id, while the phone runs CP3A A17. It could be the HAL's own build
  id, a stale runtime constant, or a response; do not swap firmware on it.
- **The full 48-byte payload and the response queue.** The `viiq` show reads
  32-byte queue slots; the firmware element is 48 bytes. The next capture must
  record the payload's DMA buffer and the rspq, not just the first slot.
- **A first inference.** Nothing has been registered or invoked on the TPU.

## 3. Routes and their status

| Route | Status | What it is / why |
| --- | --- | --- |
| **P1a: stock HAL in the vendor chroot** | **live** | `entry[1]` + `entry[3]`; the only place the setup has a producer. U404 created the group; next is `entry[1]` on a fresh boot. |
| P1b: stock delegate (`libedgetpu_util.so`) | known | Creates groups, but never sends the firmware setup; it is the client half whose peer is absent (U362). Useful after setup, not as the producer. |
| G0: stock Android capture | partial / blocked | U400 booted stock after the factory reset, but a `user` build denies root, dmesg and vendor files. Needs a debuggable stock or a second phone; the runbook is TPU-STOCK-ORACLE.md. |
| R-KCI: direct KCI codes | exhausted as a producer | Codes 6, 15 and 16 are dispatched but not setup; code 15/16 reject host-built elements (U370-U380); the firmware's log is the oracle. KCI remains useful for transport checks and firmware info. |
| Static firmware analysis | closed / blocked | No public producer (U367); the log-site index is not resolvable from the image (U383); the element builder runs at runtime from HAL objects (U339). |
| Product path | written, blocked on D1 | `omamobile-tpu` gate/selftest; `tpu-setup-proven` is written only by a real inference. |

## 4. Milestones

### M0: transport alive (done, U402)

**Pass:** `omamobile-tpu --gate` -> `ok`, `fw_info` non-zero, `spent:false` on
a fresh boot; `/dev/janeiro` exists; the 50% limit active.

### M1: the HAL's setup path on a fresh boot (next)

**Why:** `entry[1]` failed before it could open the device; with `/dev` present
it may now send the setup. This is the cheapest remaining producer attempt.

**Steps (one boot):**

1. Stop the modem; reboot; wait for SSH; check the gate and `spent:false`.
2. `mountpoint -q $R/dev || mount --bind /dev $R/dev`; `ln -sfn janeiro
   /dev/edgetpu`; `ln -sfn janeiro /dev/edgetpu-soc`.
3. `timeout 30 chroot $R /vendor/bin/edgetpu-run-new halcall init >
   /var/tmp/halinit4.log 2>&1`; read the log, `viiq`, the gate and dmesg.
4. If `entry[1]`/`entry[3]` return status lines and the gate changes, record
   the exact bytes and go to M2. If it hangs (RC=124), stop; do not repeat in
   this boot.

**Pass:** the gate's answer changes (not `type 0`), or `viiq` shows a setup
element and the firmware log names a different check. **Stop:** a reset, a
second power-up, an oops, or a dark TPU. **Rollback:** reboot; no slot-B write.
**Risk:** medium (a reset is possible; the phone is on the charger, battery
48%).

### M2: capture the full setup element and response

**Why:** the U404 slot's first 32 bytes are not the whole 48-byte element; the
producer's bytes are the input M3 replays.

**Steps:** start the `device` client in the background with a 300 s timeout;
read `viiq` while alive; save the first 48-byte element and the rspq; kill the
client; reboot. On the next boot, replay the element with
`edgetpu-run-new setup`/`mapped` (one element per boot), checking the gate and
the firmware log.

**Pass:** the firmware's answer differs from `type 0` and the gate clears.
**Stop:** the gate is unchanged after two clean replays; stop and re-read the
producer. **Risk:** medium (one power-up per boot).

### M3: gate clears and the first inference

**Steps:** after a replay clears the gate, run the delegate on a small compiled
model (`out/a17-edgetpu/earcheek_classifier.tflite` or a Coral-compiled model)
inside the chroot; then `tools/tpu-acceptance` / `tools/tpu-exec.py`. Record
the model hash, the input/output counts and the result.

**Pass:** the model's output matches the CPU reference within the test's
tolerance; `omamobile-tpu --selftest` exits 0 and `tpu-setup-proven` exists.
**Stop:** a firmware crash or an oops. **Risk:** medium.

### M4: product path

`omamobile-tpu` must stop claiming setup until the marker exists; the service,
gate and selftest already run at boot. Add the inference check to the package
test against a fake door, not the phone. Then the release notes and
`docs/DEVICES.md` can name the TPU as working.

### M5: package and docs

Update `TPU-STATUS.md`, `TPU-HISTORY.md`, this plan, `prompt.md`, and the
package version; run `tools/pr-check`; no identifiers or vendor blobs.

## 5. Gated runbook

**R0 (read-only).** `tools/phone-smoke`, `omamobile-tpu --gate --json`, battery
capacity, `systemctl is-active omamobile-modem`, `/dev/janeiro` and the
`edgetpu` symlinks. Stop if the gate is not `ok` or the TPU is `spent`.

**R1 (M1, reboot).** Stop the modem; reboot; verify; mount `/dev`; run
`halcall init` under `timeout 30`; read the log/`viiq`/gate/dmesg. Expect the
entry statuses or a clean hang; stop on a reset/second power-up.

**R2 (M2, capture).** Background `halcall device`, read `viiq` alive, save the
element and rspq, kill, reboot. Expect a 48-byte element; stop if the group is
absent or the process resets the phone.

**R3 (M2 replay).** One element per boot with `setup`/`mapped`; expect a gate
change; stop after two unchanged replays.

**R4 (M3 inference).** Delegate on a small model; expect the reference output;
record `uname -r` and the date.

## 6. Decisions and do-not-repeat

- **The stable base is the base.** `wt-tpu-stable` is `kernel-2026.11.13` plus
  the TPU series; `out-tpu`/`-tpu3` are development builds and are not the
  base for a flash. Rev 50's P0a did this.
- **One power-up, never `rmmod`.** U381/U382 are hardware facts, not opinions.
- **The stock HAL's device view.** `/dev` must be bind-mounted and
  `/dev/edgetpu`/`/dev/edgetpu-soc` must point at `janeiro`; without it
  `entry[3]` returns 2 and `entry[1]` hangs with no KCI.
- **The stale harness.** The chroot's `edgetpu-run` is from Nov 6; use
  `edgetpu-run-new` built from the current source. `cannot open hal` was a
  model-file error, not a HAL error.
- **`viiq` timing.** Read it while the client is alive; empty afterwards is
  expected.
- **The A14 build word.** `0x6487a25e` in the HAL's first command is not proof
  the phone runs A14; the gate's `fw_info` is A17.
- **Do not claim G0 passed.** U400 is a partial capture on a production build.
- **Keep the 50% charge limit.** It is the owner's setting; do not change it.

## 7. References

- [TPU-HISTORY.md](TPU-HISTORY.md): U-records and the archived rev 50 plan.
- [TPU-STATUS.md](TPU-STATUS.md): U400-U404, the live status.
- [TPU-STOCK-ORACLE.md](TPU-STOCK-ORACLE.md): the G0 capture runbook.
- `prompt.md`: the handoff with commands and paths.
- `tools/edgetpu-run.c`: the harness (`hal`, `halcall`, `setup`, `mapped`).
- `~/omamobile-kernel/wt-tpu-stable`: the kernel worktree (uncommitted TPU
  bring-up and `viiq`).
