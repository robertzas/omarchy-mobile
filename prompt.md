# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201, Janeiro/Abrolhos)

**Rev 127, 2026-11-18.** Read first: `AGENTS.md` (safety, non-negotiable), `manual_prompt.md` (mission/authorization), `device/cheetah/TPU-PLAN.md` (plan of record), `device/cheetah/TPU-STATUS.md` (live status), `device/cheetah/TPU-HISTORY.md` (evidence log, append-only). This file is the operational handoff: keep it current as work progresses.

## Mission
Make the Edge TPU fully working (100%) on cheetah in `omarchy-mobile`: a model can be loaded/registered, invoked, and produce correct inference from a normal/reproducible userspace path, integrated and documented. Non-hard-brick device actions are authorized per `manual_prompt.md`, but **all `AGENTS.md` safety rules still apply** (ask before reboot/flash/irreversible writes where required; never hard-brick; announce screen/power-affecting actions; stop modem before reboot; keep slot-B/reset discipline; only one TPU power-up experiment per boot when applicable).

## Current truth (do not regress)
- **Working:** kernel driver/device node, power-up + GSA firmware load (CP3A `7ea9100f`, 925724637), KCI/VII basics, HAL device creation with compiler spawner (`entry[1]` in config+0x10), VII type-5 firmware setup accepted with physical `kci_lowmem` payload and 16 MiB scratch `0xfe000000` (rev 124-126 path).
- **Current blocker (rev 126/127):** `DarwinnApi2_VirtualDevice_RegisterGraph(inner, ...)` reaches HAL registration parser and fails `INVALID_ARGUMENT: Invalid num_interpreters: 0` (`file.cc:548`). Compiled DGC0 outputs inspected (mini and stock-large) contain DWS0 but **empty DGD0 registration vectors** (2-slot root, zero-length interpreter/model vectors). Registration metadata (`DIVE RegistrationInfo` / `RegisterInterpreterModel`) must come from HAL/util register/build path (`SetRegistrationInfo`/service flow), not from empty compiler DGD0 bytes.
- **Not done:** no graph successfully registered, no registration handle used for invoke, no inference run, no CPU-verified output, no packaged/repeatable service-level TPU inference.
- **Rule:** never claim a model/inference works without captured command/result evidence and verified output.

## Phone state snapshot (2026-11-18, U618, read-only)
- cheetah, `7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty`, ~26 min uptime at check, battery ~50% charging, `omamobile-modem` active, `omamobile-tpu` inactive.
- `/dev/janeiro` present (`501,0`). **Boot appears TPU power-up-unspent:** no `janeiro/edgetpu/power-up/gsa fw` in `dmesg`, `kci_last=0`, `fw_tracing` empty, no janeiro fds/maps, no `tpu-hold`/`edgetpu-run`/`tpu-vii`.
- Vendor chain running without device ownership: system+vnd `servicemanager`, `vendor.google.edgetpu_vendor_service@1.0-service` (5226), `com.google.edgetpu.tachyon-service` (5269), `vendor.google.edgetpu_app_service@1.0-service` (5344), `com.google.edgetpu.dba-service` (5384, no `/dev/janeiro` fd). Binderfs present; **no `/dev/socket/rpc_servicemanager` found** (fact 49 may still affect some flows).
- Artifacts: `chroot/vendor/etc/graph-dgc0.bin` (4,460,544 B, empty DGD0), `mini-fc-u8.tflite` (656 B), `detect.tflite`, `model.tflite`, `ssd_edgetpu.tflite`; tools in `/root` and chroot including `tpu-compile-a14`, `tpu-dba-client`, `tpu-exec.py`.
- **This boot is valuable:** first TPU-open/setup experiment can spend it. Plan and log every power-up attempt; do not run competing clients.

## Progress made this session (rev 127)
- Re-evaluated TPU docs, manual instructions, history, tools, and live phone state; confirmed blocker and unspent-boot opportunity.
- **Safe stride (no TPU power-up):** compiled `/vendor/etc/mini-fc-u8.tflite` with `tpu-compile-a14` in chroot via `R=/var/lib/omamobile-tpu/chroot TPU_UID=0 /root/tpu-exec.py run /vendor/bin/tpu-compile-a14 ...` producing `/tmp/mini-compiled.dgc0` (12,288 B) and cache `_1000`; verified **no `/dev/janeiro` open, `kci_last=0`, no TPU dmesg**. Output is identical to `out/tpu/mini-fc-u8-dgc0.bin` and has empty DGD0 vectors.
- Parsed DGC0/DGD0/DWS0 structures (mini, bench, stock-large phone graph): all compiled DGD0s empty; confirms compiler bytes are insufficient for HAL interpreter count.
- Updated `device/cheetah/TPU-PLAN.md` (rev 127), `TPU-STATUS.md`, `TPU-HISTORY.md` (U618), and this prompt with findings, routes, and estimates.

## Comprehensive plan (follow and update)

### Phase 0 - Evidence & safety baseline (always)
- Before risky/on-device TPU work: record `uname -r`, uptime, battery, `omamobile-modem/tpu` state, `kci_last`, dmesg tail, janeiro fd/map holders.
- **Before any reboot:** stop modem (`systemctl stop omamobile-modem`), sync, announce impact; reboot only when necessary (spent/wedged power-up or required clean state).
- **One power-up per boot:** treat first `/dev/janeiro` open/setup/register experiment as consuming the opportunity; capture logs; stop on refusal/wedge/reset signals.

### Phase 1 - Obtain valid RegistrationInfo / pass `num_interpreters` (critical path)
Try in order of evidence/cost, recording each attempt:

1. **R29 DBA binder compile/session probe (promising, uses running service):**
   - Fix `tpu-dba-client` service lookup in chroot/binder domain if needed (env `TPU_LP`, binder device/domain, correct manager context) without broad system changes.
   - `createSession` first (observe side effects, no premature compile). If safe/returned, `createCompilation` on `mini-fc-u8.tflite` then small real model.
   - Capture returned binders/status, cache/artifact paths, dmesg, and whether device/power-up was touched. Copy artifacts/logs to repo.
   - Goal: service-produced compiled/registered artifact or clear error revealing required flow.

2. **R30 HAL `RegisterGraphByBuffer*` probe with correct buffer/factory lifecycle:**
   - Extend `tools/edgetpu-run.c` with a careful debug mode to register from a compiled DGC0 buffer (stock `vendor/etc/graph-dgc0.bin` and `/tmp/mini-compiled.dgc0`) using proper util/HAL buffer APIs (avoid known `AllocateBuffer` crash context; prefer sequence consistent with HAL internals).
   - Must run after successful `halcall device` setup in same first-power-up context, with inner device (wrapper+8), and no competing holder.
   - Build with Android clang/bionic (`~/.cache/omamobile/toolchain/clang-r596125/bin/clang`, `out/vendor-chroot-edgetpu/root` libs) if toolchain present; deploy and test once per boot.

3. **R31 Vendor/HAL service-assisted registration path:**
   - Investigate binder-only route through running vendor/app/tachyon services given absent `rpc_servicemanager` socket; inspect service APIs/manifests/logs. Use `tpu-chain-exec.sh`/`tpu-tachyon-run` knowledge but avoid duplicate device ownership.

4. **R32 RegistrationInfo schema recovery (fallback, offline-heavy):**
   - Use util/HAL symbols/strings (`SetRegistrationInfo` at util `0x59b7d`, HAL `0x3ee13b`; litebuf `RegistrationInfo`/`RegisterInterpreterModel` types) to infer minimal fields and produce candidate registration info for mini/full graph.
   - Prefer HAL-level registration attempts before raw VII type-3 firmware replay. Raw type-3 only with defensible layout/addresses; stop on verifier failures/A32 resets.

### Phase 2 - From registration to first inference (after non-zero interpreters)
- Obtain graph/registration handle; create inference request/buffers; set known input tensor; submit/invoke (HAL C API or proven VII path).
- Use smallest deterministic model first (mini FC uint8) with CPU-computed expected output; compare bytes exactly (or defined tolerance with rationale). Capture outputs.
- If invoke path differs (VII type-4/submit, request queue APIs), instrument and log statuses/firmware responses.

### Phase 3 - Stabilize and productize
- Reproducible run on fresh boot (and after modem/service interactions as applicable), clear preconditions, error handling.
- Integrate into `omamobile-tpu` / device package flow or a documented tool/service path; add self-test/diagnostic reporting.
- Document exact commands, artifacts, and limitations; update all TPU docs.

## Key facts / do-not-repeat
- Inner VirtualDevice = `(*entry3_out)+8` for util DarwinnApi2 calls; compiler spawner = `entry[1]` at config+0x10.
- Setup payload must be firmware-phys-readable (`kci_lowmem` path); scratch/iova geometry matters.
- `tpu-compile-a14` can run without TPU power-up and emits empty DGD0 registration vectors (not a registration source by itself).
- `file.cc:548` / `Invalid num_interpreters: 0` means registration metadata missing/invalid to HAL parser, even if DWS0/graph bytes exist.
- No `rpc_servicemanager` socket currently present; DBA binder service running with no device fd open.
- Never trust stale response slots without proper sequencing; never claim inference without verification.

## Artifacts and tools
- Docs: `device/cheetah/TPU-PLAN.md`, `device/cheetah/TPU-STATUS.md`, `device/cheetah/TPU-HISTORY.md`, `device/cheetah/TPU-STOCK-ORACLE.md`.
- Tools: `tools/edgetpu-run.c`, `tools/tpu-exec.py`, `tools/tpu-vii.c`, `tools/tpu-dgd0.py`, `tools/tpu-compile.c`, `tools/tpu-dba-client.c`, `tools/tpu-chain-exec.sh`, `tools/tpu-tachyon-run`, `tools/tpu-setup-payload.py`, `tools/tpu-fwsetup.sh`.
- Graph/model artifacts: `out/tpu/full-dws0.bin`, `out/tpu/mini-fc-u8-dgc0.bin`, `out/tpu/dgd0-m15-buf.bin`, `out/bench/graph-dgc0.bin`, phone `vendor/etc/graph-dgc0.bin`, phone `/tmp/mini-compiled.dgc0`, `vendor/etc/mini-fc-u8.tflite`.

## Hours remaining estimate (rev 127)
- **3-8 h** to first valid registration (pass num_interpreters / obtain usable RegistrationInfo).
- **2-6 h** to first verified inference after registration.
- **4-8 h** to stabilize, package, and document for repeatable use.
- **Total 9-22 focused hours**. Largest uncertainty: opaque HAL `SetRegistrationInfo`/buffer-factory/service interaction and one-power-up-per-boot debugging cadence.

## How to continue (next agent/session)
1. Read this file + `TPU-PLAN.md`/`TPU-STATUS.md` tail + recent `TPU-HISTORY.md` entries.
2. Re-check phone baseline (battery, modem, unspent TPU state, running holders/services) read-only before acting.
3. Execute Phase 1 starting at R29 (DBA probe) or R30 (HAL buffer-register probe), choosing based on current boot state; preserve unspent power-up until the chosen first experiment is ready and fully logged.
4. After every meaningful attempt, append evidence to `TPU-HISTORY.md`, refresh `TPU-STATUS.md`/`TPU-PLAN.md`/`prompt.md` (including revised hours), and commit only your files if others have uncommitted work.
5. Do not stop at analysis if a safe, high-value next experiment is prepared and authorized; stop only for real blockers, safety limits, or missing information - and record blockers precisely.
