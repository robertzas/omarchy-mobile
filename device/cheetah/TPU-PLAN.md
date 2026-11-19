<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

## Rev 132 status (2026-11-18): handoff — graph format is the next blocker

Work was paused at the user's request. Read **`device/cheetah/TPU-HANDOFF.md`** before any further action; it contains the complete state, paths, hashes, current failure boundary, benchmark assets, cleanup state, and a continuation prompt.

Current facts: the stable kernel is `7.3.0-rc6-omamobile-push1-g22583842f54d`; setup and DBA session/buffer paths work; production DGC0 reaches firmware registration and returns error 3 even at context-region physical address `0x92200000`; raw cheetah DWN1 fails its flatbuffer identifier check. No model has run and no inference is claimed. The available DGC0 is from the tegu build, so the next task is **cheetah-compatible DGC0/DWS0 provenance and verifier/registration schema analysis**, not another memory or binder experiment. The last boot is spent; no new power-up is authorized by this handoff.

## Rev 131 status (2026-11-18): the setup payload is fixed in the kernel sync path

The DBA chain is now complete and reproducible: `tpu-hold`, system/vendor managers, Power, thermal, App, DBA, allocator and `mapper.pixel.so` all start; the client uses `getService` after starting a binder thread pool. AHardwareBuffer allocation/readback and `createCompilation` reach HAL. The remaining failure is firmware setup error 9 because the stock runtime sends a 128-byte payload at its ordinary IOVA with no scratch address.

Userspace open/ioctl/GOT interposition was rejected as too fragile for this path. Kernel commit `430d87a2f` instead handles the setup at `edgetpu_device_group_sync_buffer()`: it copies the finalized 128-byte payload from the pinned mapping, fills the scratch IOVA, allocates DMA32 memory, and rewrites the 48-byte command element before the userspace doorbell. The integrated `W=1` build is clean. The next approved slot-B push uses kernel `g430d87a2ff4f`; then run the held DBA mini compilation. No model has run yet.

## Rev 130 status (2026-11-18): DBA session and buffer path work; hold the device for compilation

The full stock service chain now works on the 2026.11.15-based kernel. `AServiceManager_checkService`, root `createSession`, AHardwareBuffer allocation/readback, and `createCompilation` all reach DBA. Required pieces are matching system-domain libbinder order, Power/App/DBA/allocator services, `/vendor/lib64/hw` for `mapper.pixel.so`, a nativewindow-only client, and a lookup-only warm-up. Do not link `libandroid_runtime` into this client.

The current blocker is power ownership, not binder or model parsing: `createSession` finalizes and powers down its group, then compilation fails with `No more mailboxes available` / HAL 14. **For DBA, run the chain with `START_DBA=1` and the default `tpu-hold` enabled.** `NO_HOLD=1` is only for the single-process raw HAL probe, where setup and registration happen before the client closes its fd. The next boot uses the hold and compiles the mini TFLite model through DBA. No model has run yet.

## Rev 129 status (2026-11-18): stable boot works; the missing low-page allocator is fixed

The 2026.11.15-based kernel `gd3e62796f88c` booted successfully. HAL entry 1 requires the registered vendor compiler service; starting it with the chroot servicemanager fixed that hang. The first full probe then powered the TPU but firmware setup failed before graph registration: `low_alloc()` could not open `kci_lowmem`, so the HAL submitted its payload at IOVA `0xfffff000` and firmware logged `Setup is not done yet received a command of type 0`. This boot is spent; no model ran.

Kernel commit `5b558ffee` ports the current physical-payload/VII support, including `kci_lowmem`, and has a clean integrated `W=1` build. Repo commit `900ab2a6` adds `NO_HOLD=1 NO_APP=1` and an explicit `R=` override to `tpu-chain-exec.sh`, so the vendor chain can start without consuming the power-up. The next approved slot-B push uses that kernel; start the chain first, verify `kci_lowmem` exists, then run `halcall infer`. The Rev 128 registration ABI, request path, stable-base rule, and acceptance gates remain unchanged.

## Rev 128 status (2026-11-18): registration ABI corrected; stable-base test is next

**Summary (what is true now):** HAL device creation and VII type-5 setup work. U617's `Invalid num_interpreters: 0` was **an explicit zero API argument, not evidence that the compiler's empty DGD0 vector caused the failure**. `libedgetpu_util.so` `0x13e558-0x13e670` rejects a non-positive count before building RegistrationInfo; the stock HAL passes one at `libdarwinn_hal.so` `0x169e0c8`. Commit `7f96463a` passes one, uses the complete compiled DGC0 by default, and fixes `AllocateBuffer`'s opaque-handle ABI. **No model has run and no inference is claimed.**

**Boot audit correction:** the phone's current boot was not unspent. Its journal records `/vendor/bin/edgetpu-run` powering the TPU at 2026-11-17 15:40:57 and aborting. The later probe therefore failed HAL entry 3 with `K1: power-up 2 refused`, before reading a model. Do not infer a new registration failure from that run. A fresh boot is required for the corrected probe and needs the owner's approval after stopping the modem.

**Stable-base requirement:** `origin/main` is merged (`5cecb119`). Subsequent test kernels use Omarchy Mobile **2026.11.15**, kernel tag `kernel-2026.11.15` / `da171eae4cb7`, with the TPU series in `~/omamobile-kernel/wt-tpu-20261115` and output in `~/omamobile-kernel/out-tpu-20261115`. The original `wt-tpu` worktree and its uncommitted state are untouched. Record the release, tag, package versions, and resulting `uname -r` with every test.

**Objective and acceptance:** a scalar mini-FC pass is only a transport smoke test. Completion requires the real detector path on a frozen 1280x720 workload with about 20 independently labeled objects, using `ssd_edgetpu.tflite` (`max_detections=20`) or `detect_raw.tflite` with shared postprocessing; `detect.tflite` is capped at 10 and cannot qualify. Compare the same model and decoded inputs on stock Android and Omarchy Mobile on this phone. Report inference and full-pipeline mean/p50/p95/p99/FPS, offload/fallback, mAP and recall. Target mean and p95 no more than 1.05x stock, accuracy within 0.5 mAP point and one recall percentage point, sustained 30 FPS with full-pipeline p95 <=33.33 ms. Run 20 warmups and three 300-frame measurements, a 30-minute soak, ten consecutive correct invocations, and three cold-boot passes. No stock TPU benchmark exists yet; it must be captured under an approved slot-A runbook, followed by a fresh read-only NV backup.

## 0. Immediate next steps (execute in order, one power-up experiment at a time)

> **Safety/protocol (AGENTS.md + TPU facts):** stop `omamobile-modem` before any reboot; announce screen-affecting actions; do not re-spend a boot's TPU power-up; a failed open/setup can spend it (`K1` behavior / one power-up per boot). Any on-device step that opens `/dev/janeiro` or can trigger device power-up is a **first-power-up experiment** for this boot: capture full logs (`dmesg`, tool stdout/stderr, debugfs state before/after) and do not run a second competing client. Reboot only when necessary and after modem stop.

### R28 (offline, no TPU, 0.5-2 h): lock the registration evidence
- [x] Re-evaluate docs, phone state, artifacts, symbols, and running services (U618).
- [x] Compile mini model on phone without TPU power-up; inspect DGC0/DGD0 (`/tmp/mini-compiled.dgc0`).
- [ ] Compare `RegisterGraph` vs `RegisterGraphByBuffer*` call conventions in util/HAL (SharedPtr/Buffer object layout, required preconditions: device open, setup complete, buffer factory configured, compiler assigned). Add a minimal debug mode in `tools/edgetpu-run.c` only if needed to probe safely (separate build/binary, preserve existing behavior).
- [ ] Extract/record likely `SetRegistrationInfo` builder call sites from offline binaries (util/HAL offsets, xrefs from strings `0x59b7d` util, `0x3ee13b` HAL) for future schema recovery (R27). Do not guess schema in code without evidence.

### R29 (next fresh boot, attended): stable HAL registration and inference probe
Goal: run the corrected raw `RegisterGraph` path once on the stable-base kernel, using `/tmp/mini-compiled.dgc0` (12,288 B, sha256 `4e4ec8fc…2546`). Do not retry DBA here: its repeated API/binder route is already falsified (U491 and related history).

Preconditions:
- Stop the modem as part of the approved reboot; boot the 2026.11.15-based TPU kernel and record `uname -r`, the tag, and package versions.
- Verify from the journal that this boot has no prior power-up. Do not rely on `kci_last` or the absence of a current holder.
- Push the binary built from commit `8b12a0a6` and compare sha256 `5456f32b…c915` on both sides.
- Start `dmesg -w` to the laptop first; run only `HAL_SECOND_MODEL=/vendor/etc/graph-dgc0.bin edgetpu-run-new halcall infer 25 /tmp/mini-compiled.dgc0` under `timeout`, with no competing TPU client. The mini inference is the gate; the optional second graph only reports detector tensor sizes in the same power-up.

Expected: HAL entry 3 succeeds, setup completes, `RegisterGraph` no longer reports the explicit zero-interpreter error, and a non-null graph reports one input and one output. A spent-boot refusal means stop and audit the journal, not retry. If registration succeeds, proceed directly to request/input/output setup and one inference in the same power-up, comparing the uint8 result with `mini-fc-cpu.bin` (`6`). Capture tool output, kernel log, graph/tensor bytes, and any IOMMU/firmware error before closing the device.

### R30 (if R29 needs an ABI comparison): opaque by-buffer registration
Use `DarwinnApi2Buffer *buffer` exactly as returned by `AllocateBuffer`; pass that handle directly to `CopyFrom`, `RegisterGraphByBuffer`, and `Buffer_Free`, with `num_interpreters=1`. Select a replicated firmware-accessible memory option and `AllocateBufferOptions(1, -1)` rather than assuming null options are valid. The raw path is primary; do not spend a boot on the old inline-SharedPtr or zero-interpreter variants.

### R31 (after mini inference): detector graph and 720p pipeline
Register `ssd_edgetpu.tflite`'s embedded executable or the raw detector backbone, prove actual TPU offload rather than CPU fallback, and implement resize/input copy/output copy/postprocessing with a 20-detection ceiling. Produce CPU/reference tensor comparisons before measuring video. Reuse the same frozen decoded-input hashes and postprocessing for the later stock comparison.

### R32 (offline/on-device replay, 3-8 h): RegistrationInfo schema recovery and raw type-3 (fallback R27)
- Use util/HAL litebuf type strings and builder code to recover minimum `RegistrationInfo`/`RegisterInterpreterModel` fields required by HAL parser (num_interpreters, per-interpreter model/executable/buffer refs).
- Synthesize candidate RegistrationInfo for mini graph/full graph and attempt HAL registration path first (safer than firmware crash loops), then raw VII type-3 only if schema/addresses are defensible.
- Stop immediately on verifier failures or firmware abort/reset patterns (see facts/do-not-repeat).

### R33 (final acceptance): stock parity on the real workload
- Capture stock Android's TPU latency and detections on the same phone, model, decoded inputs, firmware, preprocessing, and postprocessing; then repeat on Omarchy Mobile. Follow stock with a fresh read-only NV backup.
- Require the Rev 128 accuracy, latency, sustained-rate, cold-boot, and reliability gates. Preserve machine-readable reports and evidence of delegated operators; a mini-FC pass or detection count alone is not completion.

### R34 (after R33 passes): packaging and service integration
- Integrate the proven path into `omamobile-tpu`/device services with boot sequencing, power ownership, safe suspend/resume behavior, logs, and an inference self-test.
- Keep capability reads separate from power-up. Prevent competing clients and stale graph/buffer handles; ten invocations and three cold boots must pass without IOMMU/firmware errors or silent CPU fallback.
- Update `TPU-STATUS.md`, `TPU-HISTORY.md`, `prompt.md`, package docs/scripts, and the stable-base evidence. Package only after the 720p stock-parity gates pass.

## 1. Load-bearing facts (condensed)

| # | Fact | Evidence |
| --- | --- | --- |
| 1 | Runtime VA = file offset + `0x0FFFF000`; CP3A `7ea9100f` is the loaded firmware on phone. | TPU history/facts, U529/U524 |
| 2 | One TPU power-up/open opportunity per boot matters; a bad/wedged flow can spend the boot. Mask `omamobile-tpu`, stop modem before reboot, keep experiments isolated. | facts 15/48, AGENTS.md |
| 3 | Type-5 setup payload must be physically readable by firmware (`kci_lowmem`); scratch mapping/iova geometry is critical (`0xfe000000`, 16 MiB). Setup is accepted. | facts 14/19/51-56, R24 |
| 4 | HAL config must include compiler spawner at +0x10 (`entry[1]`) for device path to proceed past compiler gate. | U615, U617 |
| 5 | `entry[3]` out is wrapper; inner `VirtualDevice` is at wrapper+8 and is required by util C API/buffer factory paths. | U616, U617 |
| 6 | HAL `RegisterGraph` fails `Invalid num_interpreters: 0` (`file.cc:548`) on TFLite and compiled DGC0/DGD0 inputs tested. | U617 |
| 7 | Compiled DGC0 containers (mini and stock-large) embed DGD0 sections with empty interpreter/model vectors (2-slot root). DWS0 is present; DGD0 is not sufficient registration info for HAL parser. | U618, artifact parse |
| 8 | `libedgetpu_tflite_compiler.so` (`CompileTfliteFlatbuffer2`, via `tpu-compile-a14`) can compile offline in chroot without TPU power-up and produces deterministic mini DGC0 identical to existing mini artifact. | U618, phone compile |
| 9 | Registration metadata path is HAL/util-driven: strings/symbols `SetRegistrationInfo`, `RegistrationInfo`, `RegisterInterpreterModel`, `CompileModel`, many `RegisterGraph*`/buffer APIs. | util/HAL strings+nm |
| 10 | `rpc_servicemanager` socket not present on current phone; historical HAL register-by-buffer flow blocked on it (fact 49). DBA binder service is running. | U618, fact 49 |
| 11 | DBA binder interface exists: `com.google.edgetpu.dba.IDevice/default` createSession/createCompilation (`tools/tpu-dba-client.c`, `com.google.edgetpu.dba-V1-ndk.so`). | tool/source |
| 12 | Firmware type-3/raw graph registration path is highly sensitive (physical pages, pair allocator, DGD0 verification/layout, cluster/interpreter counts/types). Raw replay is fallback, not first choice. | facts 28-47, R17-R19, R27 |
| 13 | No model/inference is complete until registered, invoked, and output verified against reference with captured evidence. | project rule |

## 2. Stack and components

- **Kernel/driver:** `/dev/janeiro`, `edgetpu` debugfs, VII queues, KCI, `MAP_BUFFER`/`MAP_DMABUF`/`kci_lowmem`, power-up behavior.
- **Firmware:** CP3A `7ea9100f` (925724637), VII command handling, setup/type handlers, registration/invoke semantics.
- **Userspace vendor:** `libdarwinn_hal.so` (GetDarwinnHalFunctions, device/setup/register internals), `libedgetpu_util.so` (DarwinnApi2 C API, buffer factory, registration/inference APIs, `SetRegistrationInfo`), `libedgetpu_tflite_compiler.so`, Tachyon/vendor/app/DBA services.
- **Chroot/runtime on phone:** `/var/lib/omamobile-tpu/chroot` with binder nodes, vendor/system libs, models/graphs, cache `/data/vendor/edgetpu/cache`.
- **Repo tools:** `tools/edgetpu-run.c`, `tools/tpu-exec.py`, `tools/tpu-vii.c`, `tools/tpu-dgd0.py`, `tools/tpu-compile.c`, `tools/tpu-dba-client.c`, `tools/tpu-chain-exec.sh`, `tools/tpu-tachyon-run`, payload/setup helpers.

## 3. On-device run protocol (checklist)

```sh
# read-only baseline
tools/phone-ssh --fresh 'uname -r; uptime; cat /sys/class/power_supply/max170xx_battery/capacity; cat /sys/class/power_supply/max170xx_battery/status; systemctl is-active omamobile-modem omamobile-tpu; cat /sys/kernel/debug/edgetpu/janeiro/kci_last 2>/dev/null; dmesg | grep -iE "janeiro|edgetpu|power-up|gsa fw" | tail -n 30'

# if reboot needed for fresh TPU power-up: announce, stop modem, reboot
tools/phone-ssh 'systemctl mask omamobile-tpu; systemctl stop omamobile-modem; sync; systemctl reboot'
# wait for SSH, then confirm unspent state and prepare chroot binds/device nodes as needed
```

For any first-power-up TPU experiment: capture command, stdout/stderr, `dmesg` delta, debugfs (`kci_last`, group/queue/fw logs as available), and resulting `/dev/janeiro` refs. Do not start a second experiment after power-up is spent.

## 4. Decisions and do-not-repeat

- **Do not claim model load/inference without verified output evidence.**
- **Do not confuse compiler output with RegistrationInfo:** DGC0/DGD0 files can be valid compiler artifacts yet have empty interpreter registration vectors; HAL registration must build/fill RegistrationInfo.
- **Do not open `/dev/janeiro` casually:** one power-up per boot; plan and log each attempt.
- **Do not run competing TPU clients/services against the device in the same experiment.**
- **Use inner VirtualDevice (wrapper+8) for util C API calls; do not call wrapper methods as inner device.**
- **Do not assume `rpc_servicemanager` exists;** detect and adapt. Binder-based DBA/service paths may differ from historical chain behavior.
- **Stop modem before reboot; keep slot-B/reset discipline in mind; avoid screen/power-affecting actions without announcement.**
- **Record every experiment in `TPU-HISTORY.md` (new U-entry) with command, environment, exact result, and interpretation.**

## 5. Evidence pointers

- `TPU-STATUS.md` (live, newest first), `TPU-HISTORY.md` (U618 re-eval; U617 registration parser; U615/U616 compiler gate; U614 setup payload physical; R17-R24/R27 context).
- Phone state 2026-11-18: unspent boot indicators, running TPU services, DBA service present, no rpc socket.
- Artifacts: `out/tpu/full-dws0.bin`, `out/tpu/mini-fc-u8-dgc0.bin`, `/tmp/mini-compiled.dgc0` (phone), `vendor/etc/graph-dgc0.bin` (phone), `dgd0-m15-buf.bin`.
- Tools: `tools/edgetpu-run.c`, `tools/tpu-dba-client.c`, `tools/tpu-compile.c`, `tools/tpu-exec.py`, `tools/tpu-vii.c`, `tools/tpu-dgd0.py`.
