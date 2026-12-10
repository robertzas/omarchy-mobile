<!-- SPDX-License-Identifier: MIT -->
# TPU / NPU plan: the Edge TPU (Janeiro / Abrolhos) on cheetah (gs201)

> **2026-12-02:** the context-IOMMU root cause is found and fixed in the worktree; see [TPU-STATUS.md](TPU-STATUS.md). Sections below predate it.

## Goal (set 2026-12-02 by the owner): a like-stock TPU, working 100 %, then a clean PR into main

"Like-stock" means the Edge TPU behaves under Omamobile the way it does under stock Android on the
same phone. Every gate below passes on the final code before anything is proposed for main.

| gate | like stock means | state (2026-12-03) |
| --- | --- | --- |
| S1 runtime power | the TPU powers up on demand and down when idle, any number of times per boot: `pd_tpu` as a genpd with the DTZPC save/restore stock's `exynos-pd` does, the driver's `pm_runtime` calls as stock; no K1 refusal and no `tpu-hold` | **pass** (S1, 2026-12-03): pd_tpu genpd with the BLK_TPU and S2MPU save/restore, timed wakelock in the server, no `tpu-hold`; TPU-STATUS "S1" |
| S2 boot | systemd starts the stack at boot like stock's init (services up, TPU off until a client); nothing by hand after `phone-provision --tpu`; a reboot boots (no fastboot landing) | **pass** (S2, 2026-12-03): stack enabled by a vendor wants link, up 12 s after its start, TPU off until a client; `tpu-provision` starts it (or swaps at the next boot); two `systemctl reboot`s with no fastboot landing; TPU-STATUS "S2" |
| S3 OS capability | (redefined by the owner 2026-12-03: "the capability to use the TPU, no libraries, leave that to the user; a fully functional OS capability") the OS exposes the TPU and nothing more: `/dev/janeiro` with stable permissions (udev), the stack at boot, Google's runtime provisioned, thin tools to compile any quantized TFLite model with the stock compiler and run it, several processes at once; no client library, daemon, CPU fallback or consumer (the Frigate detector leaves the package) | **pass** (S3, 2026-12-03): `omamobile-tpu` 0.1.23: udev rule (`render`, 0660), `omamobile-tpu-compile`/`-run`; five public Coral models compiled on the phone and correct (4 classifiers "military uniform", deeplab person), 5 processes x 300 runs at once bit-stable, unsupported models refused with the compiler's diagnosis; detector, sidecar and Frigate plugin removed; TPU-STATUS "S3" |
| S4 stock parts unmodified | Google's binaries run unpatched where stock runs them unpatched; shims minimal and documented; kernel without bring-up prints, debug paths or experiment-only config (SELinux for R96) | pass (2026-12-03): driver = Google source + ports + S1; bring-up debug paths/prints/params gone; SELinux back to upstream; stack = vndservicemanager only, unpatched, 2 shims; W=1 clean (edgetpu, gsa, binder), checkpatch clean on our code; TPU-STATUS "S4" |
| S5 suspend | s2idle with the stack up; the TPU works after every wake | pass (2026-12-03): 27 RTC-woken `systemctl suspend` sleeps (25 x 30 s, 1 x 600 s, plus one woken by touch) with the stack and detector up, detector 300/300 identical and self-test ok after every wake, 0 IOMMU faults/oopses; a client mid-inference makes the driver refuse suspend (-EAGAIN, as stock) and the next idle sleep succeeds; TPU-STATUS "S5" |
| S6 clock and thermal | the TPU at its full clock per request; thermal limits through `tpu-thermal` | **pass** (2026-12-03): TPU at 1066 MHz (per-request power state; was 226 MHz), deeplab 27.3 -> 8.0 ms; thermal policy through ACPM POLICY_REQ and a 90 C passive trip, throttles 1066 -> 226 MHz; bus floor (INT) a documented gap; TPU-STATUS "S6" |
| S7 reliability | 30-min soak, 3 cold boots, 1000 power-down/up cycles, all on the final code | **pass** (S7, 2026-12-03, on the S6 kernel and `omamobile-tpu` 0.1.24, before the PR cleanup): 1000/1000 power cycles (genpd off between requests), 30-min 5-model soak 1,063,774 inferences 0 mismatches, 3 `systemctl reboot`s each with self-test, bit-exact golden outputs, 100 cycles and a 2-min soak; 0 kernel faults; TPU-STATUS "S7". Re-run `s7-boot.sh` after the cleanup |

Then the PR, split as the project takes it: the kernel series on `linux-omamobile` (upstream-style
commits, the owner signs off, `tools/kernel-pr-check`), and one `omamobile` PR from `main`
(`omamobile-tpu`, provisioning, device-cheetah, a condensed plan; no bring-up logs, no identifiers or
Google files; `tools/pr-check` and `tests/packages` pass). Order: S1, S2, S4, S5, S3, S6, S7, PR.

## Acceptance status (2026-12-02, D6)

| gate | status | evidence |
| --- | --- | --- |
| scalar smoke (mini FC, "6") | pass, 7/7 bit-exact (F8) | `logs/tpu/claude-20261202-sysmmu/f8-client.log` |
| real model, raw backbone on TPU + CPU post-processing | pass, identical detections (D2, D4) | `d2-compare.txt`, `d4-compare.txt` |
| 300-input corpus, accuracy gates | pass, mAP50 0.29999 / recall50 0.300 = CPU (D4) | `d4/accuracy-tpu-full300.json` |
| ten or more correct invocations | pass (300 per client, several clients per boot) | D4, D5 |
| packaged service path | pass: `omamobile-tpu` 0.1.17 installed by pacman, `systemctl start omamobile-tpu-detector` on a cold boot, 300/300 twice (D6) | `d6/pkgboot-1.txt` |
| 30-minute soak | pass: 18,000 requests, 0 mismatches, 0 errors (D5) | `d5/soak-30min.jsonl` |
| three cold-boot passes | pass: 3/3, 300/300 each, restart keeps the power-up (D5) | `d5/coldboot-{1,2,3}.txt` |

Remaining work is in TPU-STATUS.md "Next steps (from D6)": provisioning, a real Frigate, latency,
kernel print cleanup and publication, boot-success, the phone's `[omamobile]` key.

## R30 by-buffer status (2026-12-02): direct HAL buffer registration is the remaining reviewed-route candidate

CP4A.261105.040.A1 was downloaded with owner consent and does not reopen NNAPI: HAL/util selectors still return zero and all 27 parsed stock DGD0 payloads are empty (`logs/tpu/cp4a-offline-verdict.txt`). The full CP3A scan likewise found no alternate provider and 21/21 empty DGD0 payloads (`rev267-stock-inventory.txt`). No model-only, selector or registration capture is justified.

The GXP C API accepts dynamically loaded ELF libraries, not DWS0, so it is not an immediate standalone-model shortcut. Mainline GXP is only a skeleton; the matching CP4A stock boot set remains only a fallback (`logs/tpu/cp4a-stock-kernel-route.txt`). FreeTPU builds 4/4 tests but is G5-only; its external-buffer assumptions do not directly apply to Janeiro.

The remaining lead is `DarwinnApi2_VirtualDevice_RegisterGraphByBuffer`, which takes a real standalone DGC0 through an opaque mapped buffer without an external model-info argument. Public Apache-2.0 source uses this exact ABI, and CP2A R30 was planned but never actually ran (`logs/tpu/r30-bybuffer-evidence.txt`). A new `halcall buffer MODEL` client is built with replicated options and mock coverage: source `78e73a34…`, binary `498b5423…`, mini DGC0 `4e4ec8fc…`. Independent route adjudication and an exact CP2A runtime/runbook are in progress. No registration, inference, stock boot or new phone operation is authorized yet.

## Rev 267 status (2026-12-02): worker chain reaches direct DGD0, but it is an empty header; producer analysis required

Local GDB 18.1 reproduces rev266's exact second-fork failure: command-level `continue` handles the first fork, then outer `run` returns at the second fork before its Python handler. Rev267 removes command-level `continue` from catchpoint commands and resumes catchpoint stops in a bounded outer loop, selecting a live inferior after an exit. The replacement handles both forks, reaches the worker gate and completes all three inferiors normally. Capture `598c74cc…` and manifest `6f1cecaa…` pass the complete mocked suite, full build/staging, static/missing-input and scoped gates. Offline evidence: `logs/tpu/rev267-validation.txt`, `rev267-fork-original.log`, `rev267-fork-resume.log` and `rev267-controls.log`. `rev267-execution-review.txt` gave independent GO for exactly one new cold pre-registration capture. That capture ran once (`logs/tpu/rev267-result.txt`): the explicit resume driver handled the second fork, worker/compiler/builder gates passed, and H+0x1de52a0 produced a 36-byte DGD0 header. The strict parser correctly rejected it as unpopulated before copy completion; no worker output, common DGC0, registration or inference occurred. CP2A readback and complete cleanup/disarm passed; boot dabc984a… is spent.

`logs/tpu/rev267-producer-resolution.txt` resolves the buffer lifecycle and call-result ownership: A0 is after this builder's finalization/verifier, and its result is the exact DGC0 selected for common registration. Later builders cannot repair it, and output_fd correctly comes later. This is a genuine empty selected graph, not an early/wrong capture. No rev268 capture of the same FC model, A0/C8 gate move or alternate-LR experiment is justified. Historical rev216/rev218 show cheetah's traditional selector 0 and closed empty traditional route. `logs/tpu/rev267-selector-verdict.txt` completes the selector review: the known provider is constant zero and App/GXP/Tachyon startup cannot repair it. Only two offline leads remain: a distinct stock provider in the full CP3A images, or proof of model-dependent registration-record emission. No same-FC capture, selector-1 runbook or public traditional registration is justified. Preserve the working breakpoint/resume fixes.

## Rev 266 status (2026-12-02): both service memfds mmap; second-fork capture stop needs offline analysis

Rev265's self-delete-in-stop is reproduced as host GDB SIGSEGV 3/3 with local GDB 18.1, matching the phone failure class and GDB's documented prohibition on modifying breakpoints inside `stop()`. Rev266 instead installs one ordinary persistent post-call breakpoint in `install_hal_gates`; no handler creates, deletes or modifies a breakpoint. Capture `5b060203…` and manifest `1f0630f5…` pass the complete mocked suite (one object/three hits/zero modifications), repeated real-GDB persistent and fail-closed negative controls, full build/staging, inferior-free static/missing-input checks and the scoped branch gate. Offline evidence: `logs/tpu/rev266-host-gdb-validation.txt`, `rev266-controls.log` and `rev266-runbook.txt`. `rev266-execution-review.txt` gave independent GO for exactly one new cold pre-registration capture. That capture has now run once (`logs/tpu/rev266-result.txt`): persistent breakpoint behavior passed, model_fd/options_fd both allocated and mmap succeeded, and compiler submission/loop/pre-worker gates passed. The second genuine request-worker fork then returned control from GDB without capture success, before worker output or DGD0. CP2A readback and complete cleanup/disarm passed; boot dd5d8469… is spent. Keep the persistent breakpoint unchanged and stop phone experiments pending multi-inferior fork reproduction, controls and fresh exact execution GO.

A separate offline first-scalar client now builds and passes 22 API/arithmetic/negative controls (`logs/tpu/rev266-scalar-offline.txt`). It requires input {37,0,0,1} and output 6, but explicitly has no hardware execution evidence or runtime GO. It can be used only after populated DGD0 and a separate registration/execution design and review.

## Rev 264-265 status (2026-12-02): rev265 reached model_fd, then host GDB segfaulted; offline analysis required

`logs/tpu/rev264-result.txt` is authoritative for rev264. Rev264 proved real model_fd memfd allocation/mmap and options_fd allocation. The valid options FD then triggered a duplicate dynamic post-call breakpoint and capture stopped before mmap. No request submission, DGD0, registration or inference occurred. Boot 97e9fd60… is spent and archived.

Rev265 does not change properties, allocator behavior or producer/DGD0 gates. It replaces the resuming temporary post-call breakpoint with one ordinary point explicitly deleted on first hit. Capture `822753b1…` and 19-file manifest `dedfcc36…` now pass the complete mocked controls (including three consecutive allocations and duplicate-stop rejection), full build/staging, real inferior-free GDB static validation, missing-input controls, shell/diff checks and `tools/pr-check origin/cheetah-tpu-accel`. Evidence: `logs/tpu/rev265-offline-validation.txt`, `rev265-controls.log` and `rev265-runbook.txt`. `rev265-execution-review.txt` gave independent GO for exactly one new cold, pre-registration capture with those hashes. That capture has now run once and failed closed: `logs/tpu/rev265-result.txt` records setup and genuine model_fd FD23, then host GDB SIGSEGV after the first one-shot return handler, before model mmap or any options/worker allocation. No request submission, DGD0, registration or inference occurred. CP2A readback and complete cleanup/disarm passed; boot 9a64c713… is spent. Stop phone experiments pending a no-device GDB reproduction, a minimal reviewed lifecycle correction, complete controls and fresh exact execution GO.

2026-12-02 read-only revalidation (`logs/tpu/rev265-live-baseline.txt`) confirmed the phone is still on spent boot 97e9fd60…, with no capture mount, holder or watchdog and all six protected NV partitions matching the backup. The installed firmware is actually CP3A `7ea9100f…`, contradicting rev264's cleanup sentence that CP2A was restored; the execution review must account for this live-state discrepancy. The active phone payload remains rev264 and no candidate quarantine or activation exists. The default pr-check's historical model/pycache findings are documented in `rev265-runtime-tests.txt`; the scoped rev265 branch gate passes. The TPU package's 33 sidecar/protocol tests also pass in an isolated workspace test environment, which is not hardware inference evidence.

## Rev 254 status (2026-11-29): guarded type-5 setup completes with response 0

`logs/tpu/rev254-result.txt` is authoritative. The stock request was independently read through pidfd_getfd, copied unchanged to physical 0x82eb6000, and the exact CQ/RQ returned `0f000000`. Guarded setup completed and service READY was reached, resolving error 9 as physical transport, not KCI API negotiation. No DGD0 or inference occurred: the client could not link stock `libneuralnetworks.so` from the mounted NNAPI APEX. Next is a client-only stock APEX library-path correction, fresh review and cold boot. CP2A is restored and the recovery boot is clean.

## Rev 248 status (2026-11-29): finalized-request CPU pointer is not readable at END|RW

`logs/tpu/rev248-result.txt` is authoritative, with rev247/rev246 results. Three one-capture cold boots advanced through setup transport substitution and genuine CPU dma-buf discovery, then stopped respectively on `/dmabuf:system`, stock flags 7, and an unreadable recorded CPU pointer at final request read. Rev248's corrected END|RW gate passed, but 0xfffff7dfc000 could not be read. No setup element was published in any revision; no error-9 response, service READY, DGD0, registration or inference occurred.

Stop capture iterations. Offline work must trace mmap/munmap and command-buffer ownership around H+0x137eabc/H+0x13810ec and establish a valid finalized stock request source before a newly reviewed boot. CP2A is restored, no mounts/holders/watchdog remain, and the spent boot's modules stay loaded. The pre-doorbell physical-address/size gate remains mandatory.

## Rev 246 status (2026-11-29): capture stopped before publication on dma-buf link spelling

`logs/tpu/rev246-result.txt` is the complete result. The reviewed physical-transport delta allocated page 0x8307e000 for original IOVA 0xffeff000, then stopped before finalization or doorbell publication because Android names the genuine CPU dma-buf link `/dmabuf:system`, not `/dev/dma_heap/system`. No type-5 request, error-9 response, service READY, DGD0 or inference occurred. CP2A is restored, mounts/holders/watchdog are clear, NV passed, and the boot is spent with modules still loaded.

Rev247 may change only that source check to accept both exact link spellings, then must rebuild, revalidate and pass fresh exact-artifact review before another cold boot. The error-9 transport hypothesis remains open; do not claim a fix until the actual queue descriptor and response are captured. No same-boot retry or public registration.

## Rev 245 status (2026-11-29): complete handoff; guarded setup returns error 9

Use `logs/tpu/rev245-context-handoff.txt` as the authoritative handoff and `logs/tpu/rev245-new-context-prompt.txt` for a fresh context. The phone is safe with CP2A, zero TPU/Trusty/GSA modules, no mounts and no active watchdog. No inference or Frigate support exists.

The stock CP3A HAL/service now completes `+0x08`, starts the compiler loop and opens `+0x18`. Guarded setup `x1=1,x2=0x100000000` reaches firmware; `tpu-hold` prevents `No more mailboxes available`. The next blocker is `Sync VII command failed, error_code=9` at `H+0x133241c`, before service READY and direct DGD0 capture. Analyze the guarded setup/KCI request and stock mailbox enable/version negotiation, then rebuild and independently review the next minimal change before a cold boot. Do not assume a DT mailbox property fixes it or continue into public registration.

If startup does not return within five minutes, check for fastboot and use `fastboot reboot` after proving `product=cheetah` with the privately pinned serial, without flashing or changing slots. If not in fastboot and still silent, request attended recovery instead of guessing.

## Rev 222 status (2026-11-26): owner-requested handoff, two helpers still absent

The current standalone prompt is `logs/tpu/rev222-new-context-prompt.txt`; exact state and unreviewed implementation notes are in `logs/tpu/rev222-implementation-handoff.txt`. No rev222 phone operation or capture occurred and no execution GO exists. Only the shell-syntax-checked, unreviewed watchdog candidate was added; capture.gdb and run.sh remain absent, the full build/linked client/final manifests/runbook are pending, and all capture/execution/acceptance gates remain unrun. Finish and independently review the offline artifacts before any phone operation.

## Rev 221 status (2026-11-25): persisted new-context handoff, no implementation or execution GO

The current standalone prompt is `logs/tpu/rev221-new-context-prompt.txt`; the exact state, offline measurements and next sequence are in `logs/tpu/rev221-implementation-handoff.txt`. The owner requested continued work through a fully functional TPU and permits flashing the actual Pixel 7 Pro as necessary, but this does not bypass rev217 identity or the independent execution-review gate.

No rev220/rev221 phone operation or capture occurred. `tools/tpu-cp3a-capture.gdb`, `tools/tpu-cp3a-run.sh` and `tools/tpu-cp3a-watchdog.sh` remain absent; the full build, linked client, final manifests/runbook and independent execution review remain pending. Complete those offline artifacts first. Only a reviewed capture yielding populated direct DGD0 plus identical embedded DGD0 can justify a separate registration/execution runbook; scalar 6, benchmark, corpus, invocation, soak and three-cold-boot acceptance remain separate later gates.

## Rev 220 status (2026-11-25): capture implementation in progress, no execution GO

Current handoff is `logs/tpu/rev220-implementation-state.txt`; new-context instructions are `logs/tpu/rev220-new-context-prompt.txt`. No rev220 phone command, firmware change, cold boot, service, capture, registration, inference or acceptance run has occurred. Rev220's design review was implementation GO only.

Offline complete: exact five-image CP3A payload/APEX layout and manifest; payload parser and negative controls; capture-only client/property-shim syntax checks with `/opt/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang`. Client source hash `11c7a284cae39fd4130cdfe85f21ea156c0e9eeac4a2ce0412f9c695cd042d87`, props `b2de29edd3bf9e24fe30e6e8660a51c80fa2b4f1fbac99f1d4304149e433d004`, payload `f5e53cc178a181a142e589d3d718f5322d80203edabfff9df998d3305cb93fdf`, build script `2a1c0902479fad0206e361cf0b5bf51982ac0f98f8ac1b208716808a9cd38a4a`.

Still required: create `tools/tpu-cp3a-capture.gdb`, `tools/tpu-cp3a-run.sh` and `tools/tpu-cp3a-watchdog.sh`; run full build/manifest/negative-control tests; write final DRAFT runbook; obtain fresh exact-artifact independent execution GO. Only then stage and use a true cold capture boot. Direct DGD0 and common DGC0 must pass rev219's exact gates before public registration; empty or mismatched data is a negative and no retry.

## Rev 219 status (2026-11-24): cold NNAPI producer verified; design capture before registration

`logs/tpu/rev219-cp3a-nnapi-producer-analysis.txt` proves a genuine model-derived DGD0 producer in CP3A cold NNAPI, correcting the initial chain. The compiler virtual call is H+0x153a358 -> H+0x1547b30, then H+0x15480ec -> H+0x1c85384 -> normal mode-zero H+0x1c856a0 -> H+0x1de5090. H+0x1de5090 consumes compiler graph/interpreter state; it is not a static empty-table writer. DGC0 carries the resulting embedded DGD0 into common pre-registration H+0x1538fc0; optional public model info is disengaged and NnapiModelInfo remains separate.

Capture only: at H+0x1de52a0 read DGD0 pointer sp+0xd8 and length sp+0xc8 before teardown/copy, requiring cold LR load_bias+0x1c859bc. If proceeding, stop at H+0x1538fc0 with cold LR H+0x153a494 and correlate embedded DGD0 before H+0x13334fc. Empty/invalid output is a negative, never a registration retry. Proper stock NNAPI lifecycle reaches internal type-5 setup without Tachyon/GXP, but actual setup remains a runtime gate.

Rev218 closes direct traditional empty-DGD0 registration (type 3 / zero-interpreter rejection); it does not close this distinct cold producer. Exact final ledgers supersede both earlier inconsistent identity tables. Next is offline capture-runbook implementation and independent review under rev217 identity requirements. No phone operation or inference has occurred.

## Rev 217 status (2026-11-24): factory reset authorized only after intrinsic cheetah identification

The owner expanded authorization to flashing, resetting and factory resetting the actual Pixel 7 Pro (`logs/tpu/rev217-identity-and-factory-reset-authorization.txt`). Multiple devices may be attached, so IP/USB/attachment order is not identity. Every operation and every write/reset requires fresh intrinsic proof: Linux compatible `google,gs201-cheetah`, or fastboot `product=cheetah` plus privately pinned serial passed explicitly to every fastboot command. Stop without writing if uncertain. No serial or other identifier may be logged or committed.

No factory reset has run. It remains a separate reviewed destructive workflow naming userdata and metadata erasure, verified recovery artifacts, private NV/userdata recovery planning, attended recovery and fresh post-stock NV backup. Calibration/NV destruction, permanent-brick risk and operations on other devices remain prohibited. This authorization does not bypass rev216's producer/setup evidence gates.

## Rev 216 status (2026-11-24): new CL925724637 producer candidate under offline validation

Public-source research found no usable producer; exact coverage and citations are in `logs/tpu/rev215-external-producer-research.txt`. The missing implementation was not present in public Coral, LiteRT, gs201 configuration or Janeiro/Abrolhos kernel sources.

A preserved CP3A factory normal payload provides a separate new candidate (`logs/tpu/rev216-cp3a-artifact-discovery.txt`). Source inner zip `fe4a98fb0be71e1c309580ebe8376fc4eed54c868d9786d12b69fd4275921ac8`; vendor `4f22d31d0d9d4c7ed71683e515bcf136ef412d62b093be1ae15c129bdf8edbb5`; CL925724637 HAL `6c0bb7ddaa30d7c729871e107cdb7361823f2acc7f92a0ae2d9254a2f305bba8`; util `adb8d5a9891bff99df23b8c9e1693afd653c37af9ff4f99bad14178a288443fb`. It contains BuildableRegistrationInfo/RegisterInterpreterModel, SetRegistrationInfo and model_info_scratch post-map mapping. Rev216 is resolving selector reachability and matching firmware/setup compatibility. Marker presence is not execution evidence; no phone operation or binary transplant has occurred.

## Rev 214 status (2026-11-24): legacy producer semantics resolved; no genuine producer or safe stock oracle

`logs/tpu/rev214-a14-legacy-producer-analysis.txt` resolves the matching A14 parser sufficiently to close the producer question. Root field 0 contains interpreters; nested model records hold an offload-registration index, a model index and an inline 12-byte address/size descriptor. Indices select actual graph-owned arrays, and descriptors require real nonzero non-wrapping post-map device mappings. Matching A14 userspace merely transports an existing opaque model-info buffer through Graph and the serializer. It never builds interpreter records or translates mappings. The remaining out-of-image `0x0ff00acc` binder limits downstream address-class knowledge but not this verdict.

`logs/tpu/rev214-stock-oracle-feasibility.txt` finds no safe stock oracle. Stock needs Android F2FS/FBE data and metadata; factory reset erases both userdata and metadata, with NV/devinfo and possible RPMB costs. U400's full-stock boot still yielded no capture under production policy. Broad flash/reboot permission is not consent to those costs, and metadata is outside the write allowlist.

No safe actionable execution route remains. Only an external provenance-valid DIVE/litebuf producer with real graph-owned post-map state and A14 compatibility, or exact-CP2A derived-handler/type-10 proof, can reopen work. No phone or destructive-install experiment is justified.

## Rev 213 status (2026-11-24): all current producer/registration routes are evidence-blocked

`logs/tpu/rev212-chip-capability-analysis.txt` closes the DIVE producer route. The queried object is `ViiResourceInterface`, constructed only as `VirtualDeviceResources` by both providers. Its +0x40 target `H+0xc52760` returns 0 unconditionally; util `U+0x10ddd8` agrees. No alternate provider implementation or configuration can return 1. CreateDriver/SubmitToVii therefore always use traditional VII, and rev210 cannot produce populated DGD0.

Together with `logs/tpu/rev212-firmware-handler-assessment.txt` (CP2A base-only type-1–7 dispatcher, no evidenced handler installer), this leaves **no actionable execution route with current artifacts**. Do not run another cold boot, capture or registration. The goal is blocked pending external evidence: a real offline populated-DGD0 producer plus matching A14 semantics/compatibility, or exact-CP2A function-level proof of a reachable derived dispatcher and type-10 acceptance. No synthetic metadata, capability forcing, firmware patching or exhausted sweep can satisfy that gate.

## Rev 212 status (2026-11-24): firmware dispatcher closes CP2A type 10; producer evidence is the only re-opener

Independent firmware assessment (`logs/tpu/rev212-firmware-handler-assessment.txt`) reconciles rev210 with Rev186: CP2A `52c1cccd…` has only base VII dispatch for types 1-7, so the selector-10 registration is rejected at `vii_handler_layer.cc:293` before DGD0 or graph-memory checks. This holds regardless of DGD0 capture. The rev211 capability fork explains host path selection only and does not establish firmware DIVE support.

No legitimate missing initialization is evidenced. Downstream and mainline both perform GSA firmware load followed by `GSA_TPU_START`, which rev210 shows succeeding. No derived-handler installer exists in the evidenced path; U500 found GSA INACTIVE, so there is no running instance to adopt. Correct the historical version attribution: U471/U472's LowLevelDriverImpl/vtable addresses are CP3A `7ea9100f…`, not CP2A. Do not rescan those addresses, patch firmware or force capability values.

Verdict: **no actionable phone route with current evidence**. Legacy type 3 remains conditional only on a provenance-valid populated DGD0 or a genuine producer; none exists. The alternate-resource analysis is the remaining offline producer investigation. A phone experiment requires concrete new evidence and fresh independent review, not another cold boot by itself.

## Rev 211 status (2026-11-24): rev210 public gate passed, actual path bypassed every internal stop

Rev210 ran once in a separate session and is a definitive negative. `MAIN STOP`, `PUBLIC SYMBOL`, `PUBLIC HIT` and the exact vptr/target/opcode checks passed, but execution never hit `H+0x1509530`, `H+0x15094d4` or `H+0x14eea64`. It continued to firmware registration error 3 and normal exit. There is no CAPTURE SUCCESS, DGD0/options/parameter artifact, scalar result, inference or acceptance pass. The current internal-stop capture design is closed; do not repeat it on another cold boot.

Evidence is `logs/tpu/rev210-capture-launch.log`, `logs/tpu/rev210-capture.dmesg.log` and the independent `logs/tpu/rev211-capture-outcome-audit.txt`. Remote GDB is sha256 `7d9e627462f8ceda0995fc76542b7dac4a095c5d64e71a6e89a50d4f616d20f0`; the audited dmesg snapshot is `394608a96574c7097cc4726e45095acd9e6a2e72cdf56122a2a4cb08f12c3935`. The same boot is spent. Read-only cleanup verification found no vendor/capture process, timer/watchdog identity, chain mount or chain symlink, with device/KCI/debugfs/directory metadata restored and the modem still failed.

`logs/tpu/rev211-missed-stops-analysis.txt` proves the wrapper invokes vtable +0x40 and that RegisterGraphWithCopy delegates normally. The decisive omission is the SubmitToVii chip-capability fork: value 1 enters the DIVE path, while any other value branches to traditional registration at `H+0x14ddb50`. Rev210's missed stops plus firmware response establish the latter path. Its exact mini graph has only the 56-byte empty DGD0 and rejects the strict population gate (`logs/tpu/rev211-mini-dgd0-check.txt`). Thus no genuine capture point exists on the taken path.

Next work is offline identification of the chip object's vptr+0x40 implementation and whether capability 1 is valid for cheetah. A different DGC0 alone cannot prove it. Any future experiment requires that evidence, fail-closed gates at `H+0x14dda5c` and `H+0x14ddb50`, deterministic helpers/literal cleanup, complete registration-marker rejection and fresh independent GO. No genuine populated candidate or registration/execution runbook exists yet.

## Rev 210 status (2026-11-24): handoff with validated symbol gate and mount cleanup

The owner requested a persisted new-context handoff before another capture. Use `logs/tpu/rev210-continuation-prompt.txt`. Full evidence is `logs/tpu/rev210-capture-implementation.txt`; the proposed `logs/tpu/rev210-capture-runbook.txt` is a DRAFT (`dc462d069e92f74f932e6f914313c63fa45d65d359c5b3ce1a992eff766cc6a3`) and requires fresh independent GO before execution.

The corrected GDB script passed no-device symbol validation: numeric main entry, module-verified concrete public breakpoint in `libedgetpu_util.so`, then kill before halcall. Final hashes are GDB `77fd4bb811d0620605b7bddc3f983552a8220902e9ff0d9eb8eecaf4280f896e` and launcher `3c047a7b7d2172f7ed05c590d63bb493513f6283a28008d7a173c16b683d725d`; client/dead-man are unchanged. Actual PUBLIC HIT and DGD0 remain runtime-unknown. The mount correction (`make-rprivate` on cloned sys/dev trees, host mount-ID checks and verified-private propagation) passed a disposable tmpfs reproduction without touching TPU/host sys/dev state.

At handoff the phone remains on the cold recovery boot (`fb124036-8fa3-4e13-8d91-db58923007a6`) with exact kernel, zero power-ups, no Janeiro/GSA/device, no vendor process/chain mount and failed modem unchanged. Preserve rev208's `gdb.log`-only capture directory and rev208 standard helpers. The next context must independently review rev210, revalidate the boot, then either run it exactly once or stop for a replacement true cold boot. No scalar result, inference, benchmark or acceptance pass exists.

## Rev 209 status (2026-11-23): close rev208; public GDB symbol gate must fail closed

Rev208's Trusty-only setup passed: full Trusty started with no fingerprint/AoC start, hwmgr.tpu connected, TPU cmd 4 returned 0, KCI access passed and the no-hold/no-app chain started once. The capture then failed at its remaining runtime gate. GDB never resolved `DarwinnApi2_VirtualDevice_RegisterGraph`, did not load the post-chroot inferior's symbols, and allowed the client to continue to a real firmware registration response (`error_code=3`). No `CAPTURE SUCCESS`, DGD0/options/parameters or inference exists. This was not a valid capture and must not be repeated.

All recorded services were stopped by identity. Device/symlink/KCI metadata was restored; a busy recursive-bind cleanup required debugfs remount and attended recovery. A cold power cycle returned the phone to exact-kernel Omarchy with no residual chain mounts/processes or loaded Janeiro/GSA. Evidence and every command/result: `logs/tpu/rev208-capture-execution.txt`; final dmesg sha256 `89eb03df84fad7592c68d6f848918fefe0e64d3c6176eb89b2ea0a64dbd6190a`.

Stop hardware work on the rev208 harness. Offline correction must prove that the public breakpoint is resolved and hit before any HAL/device path can continue; an exited inferior is not an adequate unresolved-breakpoint check. Any new attempt requires independent offline review and a new cold boot under the standing non-bricking authorization. No populated DGD0, scalar result, benchmark or acceptance gate exists.

## Rev 208 status (2026-11-23): corrected capture runbook has final GO

Rev207 executed one authorized fresh boot and one Janeiro probe, then stopped before the vendor chain/capture. The rev202 runbook incorrectly required `/dev/kci_lowmem`; actual KCI files are debugfs nodes. The fresh boot also lacked full Trusty because the normal AoC start skipped an old unfinished marker, producing `TZ: connect failed: -2`, `TPU cmd 4 (Trusty): -2` and `CPU reset request failed (-2)`. No graph submission, registration or inference occurred. Cleanup found no vendor services, capture process/timer or chain mounts; modules were not unloaded/reloaded. Evidence: `logs/tpu/rev207-capture-execution.txt` and `logs/tpu/rev207-capture.dmesg.log` (sha256 `04bf578baeea730060174365f95678a5cdf8c4ee6aea2f60f2eff5bd1a86fe6b`).

Use `logs/tpu/rev208-capture-runbook.txt` on the next fresh boot under the standing non-bricking authorization. It has final independent GO after correcting full-Trusty startup, KCI paths/permissions, device credentials, pre-chain failure restoration and exact mount/device cleanup. The capture inferior retains uid/gid 10000 and gains only supplementary group 1000 for `/dev/janeiro`. Rev208 GDB is `061f0f32b82c0f64cb4186bc8d7ee10c85eba26725d213003fd76d49718c3a7a`; launcher is `0542833a2224ddddb32db7cb30bb3842571a7b4fb91c25e2e28d9d47cf6557f8`; client/dead-man are unchanged. Implementation/review evidence: `logs/tpu/rev208-capture-implementation.txt`.

The operation remains capture-only before registration-command construction, with no inference. Trusty-only hwmgr.tpu availability, breakpoint reachability, DGD0 contents and runtime cleanup are the remaining runtime gates. No populated DGD0, scalar result or acceptance pass exists.

## Rev 207 status (2026-11-23): standing owner authorization recorded

The owner explicitly authorized phone modifications, reboots and other commands on the actual attached Pixel 7 Pro, without per-command approval, whenever assessed not to permanently brick it, until the owner says otherwise. This covers the rev202 fresh reboot and one capture-only TPU power-up and future non-bricking TPU work through its evidence gates. See `AGENTS.md` section 1 and `logs/tpu/rev207-standing-authorization.txt`.

Rev 206's approval blocker is superseded. The authorization does not permit credible permanent-brick risk, calibration/NV destruction, slot-A writes or weaker storage/recovery guards. Technical evidence gates, exact hashes, fresh-boot rules, logging, dead-man cleanup and stop conditions remain mandatory. Execute `logs/tpu/rev202-capture-runbook.txt` exactly; its capture remains pre-registration with no inference. Later registration/execution requires a genuine populated candidate and a safe technical runbook, but no repeated owner prompt while this authorization stands. No phone command had run under this authorization when recorded.

## Rev 206 status (2026-11-23): capture approval not granted

The required safety/current-state documents were read and `logs/tpu/rev202-capture-runbook.txt` was presented with separate requests for explicit approval of one fresh reboot and one capture-only TPU power-up. The owner dismissed the prompt without selecting either authorization. Neither operation is approved.

No shell or phone command ran; no reboot, modem restart/clear, module load, phone write, vendor-chain start, TPU power-up, registration or inference occurred. The rev 205 state and hashes are unchanged. Stop at this approval gate: do not probe the current boot or invent another hardware experiment. The next action remains explicit approval of both operations, then the exact rev202 runbook. Evidence: `logs/tpu/rev206-capture-approval.txt`.

## Rev 205 status (2026-11-23): continuation prompt and manifest finalized

Use the new-context prompt at the top of `device/cheetah/TPU-HANDOFF.md` (`rev 205`) verbatim. It consolidates the safety rules, current phone/repository state, exhausted producer paths, exact capture target/stops, final helper hashes, and acceptance criteria. `logs/tpu/rev205-continuation-manifest.txt` provides the compact artifact/evidence index and validation results.

The next action is unchanged: present `logs/tpu/rev202-capture-runbook.txt` for separate explicit approval of a fresh reboot and one capture-only TPU power-up. The prompt and independent GO are not approval. If approval is withheld, remain offline and do not invent another hardware experiment. No capture, graph execution, scalar result, inference or acceptance gate has occurred.

## Rev 204 status (2026-11-23): no historical post-map replay input

A targeted audit found no complete CP2A post-map options block in surviving artifacts. U640/U642 retain only disassembly and final registration results, including the known 56-byte DGD0 with empty model/executable vectors. The old `out/tpu-r*` and `out/tpu-vii` directories are absent, and no scratch-object pair, executable/model-info/scratch addresses, or mapped parameter array survives. Historical replay therefore cannot replace the rev-203 capture.

Continue with `logs/tpu/rev202-capture-runbook.txt` only after explicit owner approval for a fresh reboot and single capture-only power-up. Do not fabricate the missing state from command bytes or NnapiModelInfo. Audit evidence: `logs/tpu/rev204-historical-capture-audit.txt`. No phone operation occurred.

## Rev 203 status (2026-11-23): capture harness is offline-safe; owner approval is the only gate

The capture-only harness has passed final independent review with no remaining concrete offline blocker. It uses the exact `driver2::VirtualDevice` vptr `H+0x21cd0e0` and +0x40 target `H+0x14dae3c` (`RegisterGraphWithCopy`), validates public PC and all three stop instructions, saves entry parameter pointer/count, and kills before `0x15084e0` registration-command construction. `HAL_CAPTURE_ONLY=1` prevents graph-address substitution; `halcall device` receives no external model-info or second graph.

Final artifacts: client `2e4acb60769cf15508b294a5187b6f58203a9ccc518d691179a78864ccc18bb6`; GDB `f9762401768708e867b27afcad0d3216bca36890c8842266288c5980fcbb3a46`; dead-man `6df58fbc5f2d6d095d7e7e96b183b01d9d696fff4b975c75a729636d91a5275c`; launcher `effc042016f0e9f2692b448608a89c45051e7d207d7701158845a48f9ca4f60f`. The launcher self-enters a private mount namespace, remounts pristine HAL read-only, verifies helper/client/HAL/graph hashes, requires a fresh output directory and validates all artifacts including captured.dgd0.

The cleanup now closes delayed/missed/detached inferior races: capture-private PGID is recorded immediately, inferior PID/start time is required before timer/wait, and the dead-man stops GDB before SIGKILLing every non-GDB member of that exact group. Live tests cover recorded, detached, missing-identity and delayed inferiors. `tools/pr-check`, `git diff --check`, shell checks, reproducible build and offline GDB validation pass.

### Attended gate (not approved)

Use `logs/tpu/rev202-capture-runbook.txt` exactly. Obtain separate owner approval for a fresh reboot and one capture-only TPU power-up. Fresh boot is required because the current boot's module history is uncertain. Start logging before modprobe, use the exact CP2A firmware/module/HAL/graph, start only the no-hold/no-app chain, and capture once. Empty/partial DGD0 is a genuine negative, not a reason to retry or synthesize data. Every retry needs a new approved boot.

Runtime-only validation gaps: actual vptr/target and breakpoint reachability, dump readability and DGD0 contents, runtime job-control assertion, uninterruptible kernel hangs, and mandatory vendor-chain/firmware cleanup. No phone power-up, registration, inference, reboot, module load or phone file modification has occurred.

## Rev 202 status (2026-11-23): downstream population needs a pre-submit capture

Pristine CP2A `SetRegistrationInfo` at `0x1509530` is a field writer, not a standalone producer. It stores scratch, parameter, executable and model-info addresses into a live DIVE builder. Its caller `0x1509290` constructs interpreter/nested entries from graph-owned options, then serializes through `0x15094b0-0x15094d0`. Parameter buffers are genuinely mapped at `0x1509030` through `MapToDevice`; scratch/model-info buffers are likewise mapped in the live graph context. Current DGC0/DWS0 and the separate 63-byte NnapiModelInfo do not supply those post-map objects or addresses.

Consequently, no genuine populated DGD0 can be assembled from the existing offline artifacts. Fabricating host pointers or scratch pairs is not a valid conversion. A previously captured complete CP2A post-map options block would be replayable, but none exists.

### Next gate: capture-only, before firmware submission

Design and validate a minimal `edgetpu-run.c` hook that lets genuine stock HAL perform mapping, dumps the complete post-map inputs and DGD0, and stops before any firmware registration command. This is not an empty registration experiment and must not execute inference. It still requires the driver/TPU, so no step is approved yet: obtain owner approval, start logging, preserve the modem/NV state, use the verified module/runbook and stop cleanly after capture. The design must include an exact pre-submit stop condition and rollback.

Detailed ABI and dataflow: `logs/tpu/rev202-setregistrationinfo-analysis.txt`. No phone/QEMU/producer run, registration, scalar result, benchmark or acceptance pass occurred in rev 202.

## Rev 201 status (2026-11-23): close CompileModel; inspect only downstream registration

The reviewed offline tooling is clean: v8 compiler harness `3782635795f6c26f9b795c9ef926a5fc41c957bd7ef4423a848adf2cf4e39923` is reproducible and analyzer-clean, and the DGD0 inspector now rejects partial registrations and out-of-table fields while requiring both root vectors and every interpreter model. An independent reviewer verified all fixes. The in-memory complete structural control is not genuine provenance; no genuine populated DGD0 exists.

Pristine CP2A HAL analysis closes `CompileModel` as a producer. `0x210e8d4` allocates and zeroes a 48-byte RegistrationInfo, no operation populates it, and `0x210e9f4` serializes it through `0x211b4b0` before copying DGD0 into DGC0. `0x1695f58` is a CompilerSpawner IPC proxy and `0x16ace00` the real child compiler; the path never calls `SetRegistrationInfo` or `RegisterGraph`. A standalone call would reproduce empty DGD0 and is therefore not justified. The 63-byte NnapiModelInfo remains separate cache metadata.

### Next gate

Analyze the direct downstream `SetRegistrationInfo` implementation and its real `model_info_scratch`/`parameters_array`/address inputs. Determine whether stock code itself can create populated interpreter/nested entries before any device open or firmware submission. Only that genuine pre-submit producer, another demonstrated vendor implementation, or an external provenance-valid populated DGD0 can justify a new phone runbook. Do not substitute NnapiModelInfo/DWS0 or invoke CompileModel again.

Evidence: `logs/tpu/r201-tooling-and-hal-analysis.txt`. No phone/QEMU/producer run, registration, scalar result, benchmark or acceptance pass occurred in rev 201.

## Rev 200 status (2026-11-22): new vendor compiler works, but produces no registration metadata

A verified Pixel 8 CP3A.260905.009 compiler (`4869ad5cbadd9ebf98d5f090658e798e60b591da5a1eb0af2a3379b6158f57b2`, changelist 930075800) provided a genuinely new implementation without accepting Google terms or touching the phone. Its resource table contains `v6_config`/`rio_a0_config`, not cheetah `v5_config`/`janeiro_a0_config`. R200/R201 failed on those exact missing configs; R202 selected v6 but exposed a missing `--export-dynamic` link flag for the existing memfd functions.

R203 completed a real CPU-only `zuma`/v6 compile and produced an 11,840-byte valid DGC0 (`f0efce8a2e585050213cefdcc5d43cae6804a4c2d6448a011f3caefb372846a7`). R205 captured the genuine-default-options graph (`c52ef69b482e1ac07cb9c4e6f44f3443e2390e936ded05c667f77e8728954592`, 12,474 B). Exact comparison proves R205 is R203 plus the original 634-byte options blob appended to the cache container. **Both have two zero-length DGD0 root vectors and no model bytes. Neither is cheetah-compatible or phone-submittable.**

The direct harness now supports exact guarded CP3A version profiles, explicit `TPU_BOARD_PLATFORM`, bounded output-FD reading, cache fallback, and exported memfd symbols. Experiments used reproducible v6 `c37daea2e992ddc42e38286b08b184f4594660935976621d6009209420a48eb4`; the unrun static-analysis cleanup v7 is source `9a9779883850d8096a3c73cb111b52f7566130aa6d168f20c4054ce5967a6828`, binary `060e4b42bcc2d945327885267305fc7e387851bfececcf8aaaaf0239932d5eb3`. Analyzer, rebuild, `tools/pr-check` and graph/empty-DGD0 checks pass. The ext4 orphan-inode result-loss issue is fixed by clearing `orphan_file_inum` and retaining inode-12 placeholders; both VM images are clean.

### Next gate

Do not repeat FC compilation with more version/options guesses. The remaining genuine producer is stock HAL `CompileModel`/`SetRegistrationInfo`: analyze CP2A `libdarwinn_hal.so` `0x1695f58`, its NnapiModelInfo/model-scratch inputs, object requirements, and whether it can emit populated DGD0 before any device open or firmware submission. Only a real offline HAL result or an external provenance-valid populated DGD0 justifies a new phone runbook. Full R200-R205 evidence is in `logs/tpu/r200-r205-new-vendor-ledger.txt`; HAL analysis is recorded separately when complete.

No phone operation, registration, graph execution, scalar result, benchmark or acceptance pass occurred in rev 200.

## Rev 199 status (2026-11-22): correct the R197 record; close duplicate local producers

### R197 was an invalid-selector experiment

Exact CP2A init disassembly proves that its stage selectors are `selinux_setup` and `second_stage`. R197 used `--second-stage`, which reaches the fallback `Second-stage init requires an argument to main()` fatal path instead of `SecondStageMain`; earlier `--first-stage` attempts were invalid too. Its SIGABRT remains unlocated by a register trace, but rev 198's claim of a genuine staged second-stage attempt is withdrawn. The readiness gate was also invalid: CP2A has no `sys.init_performed`, while property service reports `ro.property_service.version=2`. The genuine chain is static ramdisk `/init` → `/system/bin/init selinux_setup` → `/system/bin/init second_stage`.

Normal CP2A QEMU boot still needs a separate logical/AVB/super/module plan. A CP2A vendor-boot-plus-generic recovery aggregate without incompatible vendor-kernel modules is a supported boot-research candidate, not a demonstrated App environment. Do not run it merely to seek DGD0: producer analysis below makes that unnecessary. Full stage evidence and AOSP references are in `logs/tpu/r199-init-analysis.txt`.

### Local populated-DGD0 producers are exhausted

1. CP2A vendor service `0x4870` invokes the same `CompileTfliteFlatbuffer2` as the direct harness with the same model/options/UID roles and directly returns its FD/size. Pristine App `.orig` (`87eec06b4de239702561f2fe714247ca31e709eac0b1742d1dfc7f269768518a`) authorizes and forwards those arguments unchanged through vendor vtable `+0x30`; it does not build or augment DGD0. The no-suffix chroot App is a modified authorization copy and is excluded from pristine evidence.
2. UID 1000 selects VendorConnector. AppConnector requires app IDs 10000-19999 or 30000-39999 and then genuine package/signature authorization. An arbitrary app UID or the allow-unlisted bypass is not valid. Stats-free execution is hardware-free in principle but would call the same producer, so the proposed Stats-free/App-FD experiment was cancelled before launch.
3. A14 retains the same serializer/forwarding behavior; CP3A and real Tachyon consume options-supplied model info; the cheetah Tachyon client session is unimplemented; DBA exposes no independent compile-only producer. Public source and artifact searches found no `RegisterInterpreterModel` builder or provenance-valid populated DGD0. Details and offsets are in `logs/tpu/r199-producer-disassembly.txt`.
4. **Next gate:** obtain an external provenance-valid populated DGD0 or a new vendor implementation/source with a demonstrated registration-info builder. Do not repeat local direct/vendor/App/NNAPI/DBA empty-output paths, synthetic DGD0, DWS0/protobuf substitutions, authorization bypasses or fake registrations. Only genuine producer evidence justifies a new phone runbook.

### Validated offline corrections and inspection tooling

- `tools/tpu-graph.py dgd0 FILE [--require-populated]` performs bounded read-only population checks and labels nonempty structures only as candidates pending provenance/runtime evidence. Both genuine direct outputs have two zero-length root vectors and return the expected rejection. See `logs/tpu/r198-dgd0-inspector.txt`.
- Current direct-output artifact hashes are `4e4ec8fcdffecf157d3462324518a43b3e085e83cf16ae47f32017d70fc82546` (FC) and `82809098aa2ca9231c415cd14cc54ae1a2dbecce92680f6250aa4e2d34ffe1a9` (detector), byte-identical to their older respective graph artifacts. Supersede the rev-197 handoff's mismatched hashes; see `logs/tpu/r198-artifact-audit.txt`.
- `tools/tpu-compile.c` now declares and handles output FD then 64-bit size correctly, closes the owned FD, and retains cache extraction. Its historical `out_size 55 out 0x3000` record is consistent with FD 55/size 12,288, not a pointer. New `out/tpu-client/tpu-compile-fd-v2` (`ae7f2426981f7143b7360d01fddce2b78c1adc8aa5c13293dd2a7a92d8652069`) builds warning-free and has statically verified call registers. It has not been executed because empty-output repetition is unjustified. See `logs/tpu/r199-direct-compiler-abi.txt`.

No phone or VM experiment ran in rev 199. No graph registration/execution, scalar result, benchmark or acceptance gate has passed. Scalar output 6 remains the first smoke gate after a genuine producer and successful registration exist. Final checks and source/artifact hashes are in `logs/tpu/r199-validation.txt`.

## Rev 198 status (2026-11-22): R197 is complete and closed; a real external producer is required

R197 ran exactly once in the local standard-QEMU environment. `bash /var/lib/omamobile-tpu/app-compile/run.sh setup` completed with the pristine payloads read-only, and `chroot /var/lib/omamobile-tpu/app-compile/root /tmp/tpu-load-selinux` loaded all 1,186,766 policy bytes with the required single write. The fresh `/vm-init197d` harness then invoked `/second_stage_resources/init --second-stage` after starting `/dev/kmsg` capture. The genuine init aborted with `SIGABRT` before property service returned `sys.init_performed`; the host-side `unshare` status 127 is only a harness result.

The stop condition was honored. No Stats/compiler/App registration gate was reached, the corrected App client was not invoked, and no App output FD or `app-fc-compiler-output.bin` was produced. No new syscall trace exists, so do not substitute the older `statfs` abort for an R197 root-cause diagnosis. Raw evidence and hashes are recorded in `logs/tpu/r197-result.txt`; extracted results are in `/tmp/kilo/r197/` and `out/vm-share-v2.img:/results/r197`. QEMU is stopped and both images pass final read-only filesystem checks.

### Next gate (no blind init variant)

1. Do not rerun R197, `/vm-init197d`, the rejected SELinux phone kernel, stock-recovery helpers, empty/synthetic DGD0, DWS0/protobuf model-info substitutions, or fake registrations. The exact `/second_stage_resources/init --second-stage` hypothesis is closed.
2. Obtain either an externally supplied, provenance-valid populated DGD0 or a different vendor implementation with a demonstrated real registration producer. Preserve its provenance and inspect the DGD0 offline before proposing any phone registration. An empty output is not a producer and must not be submitted.
3. No new phone registration, power-up, reboot, flash, slot-flag change or irreversible write is justified by R197. Each later phone operation still needs its own owner approval, logging and safety runbook. The phone was not contacted during R197 and remains in its documented restored state.
4. Only a genuine graph execution can open the scalar-6 smoke gate. LiteRT raw-backbone/CPU-postprocess, the 300-input corpus, stock/Omarchy parity, ten correct invocations, the 30-minute soak and three cold-boot passes remain blocked and unrun.

## Rev 197 status (2026-11-22): persisted continuation state and second-stage next step

### Attempt/result summary

- CP2A NNAPI and matched A14 NNAPI/DBA reach registration but return `Invalid command`; no inference. Physical DWS0, generic DMA32, firmware context regions and NS scratch did not change it. Public model info is DGD0, not DWS0 or the 63-byte `NnapiModelInfo` protobuf. Synthetic DGD0 previously caused firmware aborts.
- The original stock-kernel hybrid was invalid: boot-image ramdisk plus Omarchy `init_boot`/`vendor_kernel_boot`. The corrected CP41 five-image set booted recovery, proving the vendor_boot v4 layout and exact companions. adb-root attempts still left uid 2000. The four-byte root-adbd patch then caused a black screen and was rejected. Init-control recovery helpers stopped before logs in both `su` and privileged `recovery` domains; stock recovery is closed.
- The SELinux-enabled kernel push failed to boot and was rolled back. Do not push it again. The same Image works in the local VM.
- Direct CP2A compilation produced valid DGC0 for FC and the 63-operation detector, but both DGD0 vectors are empty: `out/tpu-client/direct-fc-compiler-output.bin` (`4e4ec8fc337a40e77499352e1fc5f0628be1a7eebf4b441d113c58e99882546`) and `out/tpu-client/detect-raw-compiler-output.bin` (`0fe074e26121ec50f1d4084a1f2e82f4e20e9b4a142aa5a2c56d87b52c109e3753`). No genuine populated DGD0 was found in any local CP2A/CP3A/A14/tegu artifacts. `out/tpu-client/app-fc-compiler-output.bin` does not exist.
- R95 payload delivery and read-only setup passed, but mainline `servicemanager` aborted at `selinux_status_open(true) >= 0` because there is no SELinux filesystem. Standard QEMU with `neoverse-n1` works; Android SDK emulator variants do not. Python 3.14 segfaulted during import/fork, so the static C launcher replaced it. Binder permissions and binderfs/SELinux mount ordering were corrected.
- Chunked policy writes returned `EINVAL`; one full-file write loads 1,186,766 bytes successfully. Binder managers and Stats then start, but Stats waits for property service. Full Android init still aborts at `statfs selinux` after `/dev/__properties__/properties_serial` is missing. App compilation has not run.
- `/second_stage_resources/init -> /system/bin/init` and `/init.rc -> /system/etc/init/hw/init.rc` now exist. The next untested experiment is to invoke that second-stage resource binary directly after `setup` and the single-write policy load. This is not a proven fix.

### R197 (second-stage resource init in the local VM)

1. Use standard QEMU with `/tmp/kilo/vm-root.img`, `~/projects/omarchy-mobile/out/vm-share-v2.img`, and `~/omamobile-kernel/out-tpu-20261115/arch/arm64/boot/Image`. Do not use the Android SDK emulator or push the SELinux kernel to the phone.
2. Run `bash /var/lib/omamobile-tpu/app-compile/run.sh setup`, then load policy with `chroot /var/lib/omamobile-tpu/app-compile/root /tmp/tpu-load-selinux`. Then invoke `/second_stage_resources/init --second-stage`. Capture `/dev/kmsg` and stop if it aborts; do not make more blind init variants.
3. If property service starts and Stats/compiler/App register, invoke the corrected App client once with `nsenter`, inspect the returned FD offline, and require a populated DGD0 before any phone registration. Empty output closes this hypothesis. Do not execute or register the returned graph.
4. If App compilation still cannot run, the remaining requirement is an externally supplied provenance-valid populated DGD0 or a different vendor implementation with a demonstrated real registration producer. No empty/synthetic DGD0, DWS0/protobuf substitutions, SELinux shims or fake registrations are permitted.

### Current phone and PR state

- Phone is restored to Omarchy on slot B, kernel `7.3.0-rc6-omamobile-push1-g22583842f54d`, with no Janeiro device and no TPU inference. Latest NV backup `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl` passes all seven checks. The modem reads `failed`; it was not restarted or cleared.
- `tools/pr-check` and `git diff --check` pass. `tests/packages` has unrelated pre-existing failures in `omamobile-device-lynx` bootctl drift and a cheetah dtbo diagnostic; preserve those changes.
- Clean PR worktree: `~/projects/omarchy-mobile-tpu-pr`, branch `cheetah-tpu-feature`, based on `origin/main`, clean. The bring-up tree is 1,611 commits ahead and contains unrelated work; apply only validated TPU changes to the clean worktree later. No commits have been made.
- No VM process is running. No App output FD or genuine populated DGD0 has been produced. No acceptance gate has passed.

## Rev 196 status (2026-11-21): R95 is blocked before compilation by missing SELinux infrastructure

R95 ran through payload delivery and read-only setup. All seven transferred image hashes and the client/model hashes matched. The separate pristine CP2A chroot mounted successfully on Omarchy without loading Janeiro. After correcting for the current `tpu-exec.py` interface and normal Android binder-node permissions, the genuine stock `servicemanager` still aborted. Its kernel log is explicit: `servicemanager: Check failed: selinux_status_open(true) >= 0`. The mainline host has no SELinux filesystem, so this is an unmet infrastructure dependency. Stats/compiler/App registration and the App compile call never occurred. No output FD or new DGD0 was produced, and no TPU hardware was powered.

The experiment was stopped and all recursive chroot mounts were detached. `tools/tpu-app-compile.sh stop` now handles those bind-mount trees correctly. The phone remains on `7.3.0-rc6-omamobile-push1-g22583842f54d` with no Janeiro device and no experiment processes. The private payload remains under `/var/lib/omamobile-tpu/app-compile` for reproducibility. The latest NV backup remains `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl`, with all seven checks passing.

The App/Stats compile-output hypothesis is therefore **untested**, not disproven. No genuine populated DGD0 producer is established locally. Existing direct CP2A/A14 compiler paths and all scanned caches/images provide only empty DGD0 or known synthetic artifacts. The remaining requirements are either:

1. an SELinux-enabled environment capable of running the genuine stock App/compiler service without a SELinux shim, or
2. an externally supplied, provenance-valid populated DGD0 or a different vendor implementation with a demonstrated real registration producer.

Do not respond to the missing infrastructure by adding `libselinux` shims, disabling security policy, submitting empty DGD0, substituting DWS0/`NnapiModelInfo`, or running a synthetic registration. No inference or acceptance gate has passed.

## Rev 195 status (2026-11-21): compile-only App producer experiment is ready

The complete local artifact scan found **no genuine populated DGD0**. CP2A/CP3A/A14/tegu vendor and product images contain only the same empty registration/model vectors; populated `out/tpu/dgd0-*` and `cmd-t3-*` bodies are known synthetic experiments and are excluded. The A14 legacy type-3 API only forwards caller-supplied model info and is not a producer.

The producer trace found that empty DGD0 is the genuine output of the tested FC NNAPI path, including real App authorization, a real CompilerSpawner, cold compilation and warm cache restoration. `CompileModel` receives the separate 63-byte `NnapiModelInfo`; public `RegisterGraph.model_info` remains the 16 KiB DGD0 buffer. Stats is telemetry, not a metadata channel. App `CompilerServiceOutput` is only an FD plus int64. The remaining untested producer path is therefore the App compile-output FD itself, not another NNAPI or cache invocation.

`tools/tpu-app-compile.cc` calls the stock `CompileSubgraphFlatbuffer` wrapper with flags 1 on `out/tpu/mini-fc-u8.tflite` (656 bytes, scalar-6 reference) and saves the returned FD. It never calls NNAPI, Tachyon, `prepareModel`, `RegisterGraph` or execution. The binary is `out/tpu-client/tpu-app-compile` (`0eca342b145c14dee15cbed7f67feeeec93f6a4df4876c98f7325dd507411bff`), built against the pristine CP2A `libedgetpu_client.google.so` (`a7fe6b85923ec0a0ee7d44c373b7ad56dbcdc30a4484e9a28489ae0f5ce19359`). `tools/tpu-app-compile.sh` creates a separate mainline chroot from the verified pristine CP2A images and starts only binder infrastructure, real Stats, the vendor compiler and real App service. It uses no `LD_PRELOAD`, metrics/property shims, fake registration, authorization bypass or custom graph. No Janeiro, Power, NNAPI or Tachyon is started.

### R95 (compile-only mainline producer experiment; no reboot or TPU power-up)

1. Under owner approval, copy the same 2.43 GB pristine payload into `/var/lib/omamobile-tpu/app-compile/images` on Omarchy, and copy `tools/tpu-app-compile.sh`, `tools/tpu-exec.py`, `out/tpu-client/tpu-app-compile` and `out/tpu/mini-fc-u8.tflite` into that experiment's private `bin` directory. Verify the hashes. This writes only a new userdata experiment directory; no slot or NV content changes.
2. Run the script's `setup`, which mounts all partition/APEX payloads read-only, creates only ramdisk cache directories, and installs the client/model into its tmpfs. Then run `start`. It starts dmesg logging before any services, then the real Stats, vendor compiler and App service, and waits for their real registrations. Stop on any unmet dependency; do not add a shim or substitute another service.
3. Run `client` once, then read `out/tpu-client/app-fc-compiler-output.bin` offline for populated DGD0. Do not register or execute the returned executable. A populated DGD0 would identify the App/compiler producer; an empty result closes this final genuine App/Stats hypothesis. Either is only producer evidence, not inference or acceptance.
4. Run `stop` to kill only this experiment's recorded service PIDs and unmount its chroot. Omarchy remains running throughout. Preserve the logs and output hash. No later registration is authorized by R95; that would require separate evidence and owner approval.

## Rev 194 status (2026-11-21): stock recovery closed; find a real registration producer

The original-adbd init-control recovery booted successfully, so the CP41 image-layout work is complete and is not the blocker. Delivering the payload required a tmpfs-backed `/data/local/tmp` with shell ownership and stock `shell_data_file` labels; rootfs directories could not support adb push. With that fixed, the complete 2.43 GB pristine payload transferred successfully. However, property-triggered setup stopped before creating `setup.log` in both the `su` and privileged `recovery` SELinux domains. The stop condition was met: no further stock recovery images were tried. No Janeiro load, TPU service or inference occurred.

The verified Omarchy set was restored again and boots on `7.3.0-rc6-omamobile-push1-g22583842f54d`. Fresh NV backup `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl` passes all seven checks against the phone. The modem reads `failed`; it was not restarted or cleared. The rejected root-adbd image and the later init-control images must not be reused as a path to another blind boot. `tools/tpu-stock-recovery.sh` records the failed recovery harness, not a working reference.

The next work is offline producer analysis, not another graph submission: trace how the genuine CP2A NNAPI/App/compiler path populates DGD0 RegistrationInfo, and search local vendor artifacts for a known-good populated DGD0 or alternate implementation. Real Stats/App/compiler dependencies extracted from the pristine CP2A images remain available for a mainline experiment if the evidence supports one. Do not repeat empty DGD0, DWS0-as-model-info, NNAPI-protobuf submissions, or synthetic registrations.

## Rev 193 status (2026-11-21): Omarchy/NV recovered; init-controlled stock stack ready

The root-adbd boot produced a black screen with neither adb nor fastboot. The owner entered fastboot with Volume Down + Power; the phone had fallen back to slot A. `KERNEL_OUT=/tmp/kilo/omamobile-restore bin/omamobile flash --from-slot-a` restored all five verified images and Omarchy booted successfully on `7.3.0-rc6-omamobile-push1-g22583842f54d`. No payload was pushed and no TPU module/service ran. The fresh backup `~/omamobile-backups/nv/cheetah-20261121-poststock-rootadb` passed all seven checks against the phone. The modem currently reads `failed`; it was not restarted or cleared. The root-adbd image is rejected for further experiments.

The next image removes the adb-root requirement instead of modifying adbd: `out/stock-kernel/cp41-vendor_boot-stock-stack-initctl.img`, sha256 `5ce9955ec248eb47f624a04d341cc365857d651cd42360aa4dfa2758707ef52e`. It preserves every byte of the known-booting stock-stack cpio, including the original adbd, and appends one 1,536-byte newc archive containing `tpu-stock-services.rc`. AVB verification passes. Five init-managed helpers run as root with the existing `su` SELinux domain: one-shot setup/start/client services and long-running dmesg/logcat services. The shell-writable `service.adb.root` property is only a harness trigger: 1 starts setup, 2 starts the separately approved TPU stack, and 3 starts one client. No property changes any TPU behavior or registration response.

### R93 (approved init-control boot/setup, then separately approved TPU start)

**Risk: high; attended, slot B only.** R93 has not been approved or run. The current phone is healthy in Omarchy with a fresh NV backup.

1. Stop the modem cleanly, require its marker absent, enter fastboot under owner approval, and run `KERNEL_OUT=/tmp/kilo/stock-cp41-boot bin/omamobile flash`. The staged `vendor_boot` is the init-control image above. Require recovery adbd to return and `/system/etc/init/tpu-stock-services.rc` to exist. The shell may remain uid 2000; uid 0 is no longer required. If adbd is absent, stop and use the verified rollback path rather than another binary experiment.
2. Push the same 2.43 GB payload and scripts into `/tmp/tpu-stock` as in R91. Run `adb shell setprop service.adb.root 1` once. This also restarts adbd; wait for it to return. The init-controlled setup runs as root and writes `/tmp/tpu-stock/setup.log`, starts `tpu_stock_dmesg` and `tpu_stock_logcat`, mounts userdata and all payloads read-only, generates stock linker configuration, and dry-runs Janeiro dependency resolution. Require `init.svc.tpu_stock_setup` to finish without an error in `setup.log`, both log services to read `running`, and all mounts to read `ro`.
3. Only after both logs are active, obtain the separate TPU-start approval and run `adb shell setprop service.adb.root 2` once. This starts `tpu_stock_start`, which loads stock Janeiro and starts the genuine services in order. Read `start.log` and require all real registrations. Stop on the first error; do not add a hold, interposer, fake registration, metrics bypass or alternate graph.
4. Only after registration succeeds, run `adb shell setprop service.adb.root 3` once and read `client.log`. Require compile return 0, execute return 0 and scalar output 6. Preserve any real registration cache. Any error is a stop-and-read-logs result. Restore Omarchy under a new approval and take a fresh NV backup after the stock boot.

## Rev 192 status (2026-11-21): root-adbd outcome is inconclusive; recover state first

R91's unpatched-adbd stock-stack boot reached recovery but still returned uid 2000 and `service.adb.root=0`, so its root gate stopped all payload work. The approved root-adbd variant then wrote all five slot-B images successfully, but the subsequent checks found neither adb nor fastboot. A question asking what is physically visible was dismissed, so the phone's state is **unknown**. Do not claim this variant booted, do not send further device commands until the owner reports the screen, and do not select Try again or Factory data reset. No payload was pushed and no TPU module/service ran.

The root-adbd artifact is `out/stock-kernel/cp41-vendor_boot-stock-stack-rootadb.img` (`e6a57329b9ed77f9ef98a80f8fbd71a6a6c25a6cbc75f87be272fd8da93d755d`). It changes only the adbd instruction at file/VMA `0xa613c` from `tbz w8, #0, 0xa628c` to `b 0xa628c` (patched adbd `7e8436187ada651690b7b2725cd85bc120964991044223ab8dddd3e29c45aa28`), forcing the existing root path. It passed offline disassembly and AVB verification but is not hardware-proven and must not be booted again without a new diagnosis and approval.

### R92 (state confirmation and recovery before any further experiment)

1. Ask the owner what the phone shows. If adbd appears, accept only a direct `id` result of uid 0 before considering the previously approved read-only setup. If the phone is in fastboot, do not issue another experimental boot.
2. If recovery is required, obtain the separate restore approval and use `KERNEL_OUT=/tmp/kilo/omamobile-restore bin/omamobile flash`; if the development phone fell back to slot A, add `--from-slot-a`. If neither adb nor fastboot is visible, ask the human to enter fastboot with Volume Down + Power held about 20 seconds. Do not send commands to a silent phone and do not use either recovery-menu option.
3. After Omarchy is restored, check the running slot/kernel and take a fresh read-only NV backup because a stock recovery boot occurred. No further root-adbd or TPU step is allowed until that state is recorded.

## Rev 191 status (2026-11-21): CP41 recovery boots; consolidated stock stack is staged

R90 ran with owner approval. The modem stopped cleanly and its marker was absent, all five slot-B writes returned `OKAY`, and the complete CP41 image set booted to recovery with adbd. The running kernel is `6.1.172-android14-11-g8d0115b07367-ab16385437`, exactly matching the CP41 `boot_a` source. This resolves the previous hybrid-boot failure. No TPU module was loaded and no inference ran.

The v1 recovery exposes adb as uid 2000, not root: `ro.secure=0`, `ro.adb.secure=0` and `ro.debuggable=1` are active, but adbd drops privileges and resets `service.adb.root` to 0. Both `adb root` and one direct property-trigger attempt returned to shell. Unprivileged `dmesg` is denied, so userdata was not mounted and no service was started. The exact adbd disassembly shows that `service.adb.root=1` must be present when adbd starts. A v2 image adding `setprop service.adb.root 1` to `on early-init` was built but its reboot question was dismissed; it was not flashed.

The consolidated next image is `out/stock-kernel/cp41-vendor_boot-stock-stack.img`, sha256 `0059912e9c7dc0d01a0a84dddade8050d251f7a0e5a5a4c0de43e20669464228`. It includes the early-init adb-root setting and seven required stock service definitions in an appended newc archive. All 49,307,136 bytes of the v2 cpio are preserved verbatim. Automatic starts are disabled only until the pristine mounts exist; Power's unrelated automatic triggers are omitted. The original service identities, groups, capabilities, task profiles, interface declarations and binaries remain stock. The image passes AVB verification, and its v4 layout differs from CP41 only in the two ramdisk-size fields.

The stock payload is now available locally and hash-checked: CP2A `system`, `vendor`, `system_ext`, `vendor_dlkm`, runtime/NNAPI APEX payloads, and the pristine Stats APEX payload (`out/stock-kernel/cp2a-statsd-payload.img`). The set is 2.43 GB and fits recovery's 5.6 GiB `/tmp`. Stats has its real `statsd_exec` label and CP41 recovery already has the Stats and Edge TPU domains plus `android.frameworks.stats.IStats/default` in `plat_service_contexts`. `/vendor/lib/modules` correctly resolves to `/vendor_dlkm/lib/modules`; stock `modules.load` includes `janeiro.ko`, whose dependencies are already loaded. No custom VINTF manifest, service binary patch, metrics bypass, setup interposer, hold or `LD_PRELOAD` is used.

`tools/tpu-stock-recovery.sh` mounts only userdata and pristine payload images read-only, creates writable ramdisk cache directories, generates stock linker configuration, dry-runs Janeiro dependency resolution, then starts services in stock order. `tools/tpu-system-exec.c` builds the static `out/tpu-client/tpu-system-exec` launcher used to run `out/tpu-client/tpu-nnapi-fc-stock` as uid 1000, avoiding app-UID authorization without a shim. The product image was extracted but is not included in the initial payload because the required system/vendor/system_ext VINTF metadata is present and product adds 4.38 GB without a required NNAPI declaration.

### R91 (one approved consolidated stock boot, then a separately approved TPU start)

**Risk: high; attended, slot B only.** R91 has not been approved or run. The current phone remains in the working v1 CP41 recovery with adb shell. No modem stack is running in this recovery.

1. Under a new owner approval, run `adb reboot bootloader`, then `KERNEL_OUT=/tmp/kilo/stock-cp41-boot bin/omamobile flash`. The staged `vendor_boot` is the consolidated image above; the other four images are the exact CP41 set from R90. This writes only slot B, sets B active and reboots. Require `adb shell id` to return uid 0 and `getprop service.adb.root` to remain 1. If root is absent, do not mount or start anything and do not repeat flashes.
2. Create `/tmp/tpu-stock/images` and push `tools/tpu-stock-recovery.sh` as `/tmp/tpu-stock/run.sh`, `out/tpu-client/tpu-system-exec` as `system-exec`, and `out/tpu-client/tpu-nnapi-fc-stock` as `client`. Map payloads as follows: `out/cp2a-system.img` → `system.img`; `out/cp2a-vendor.img` → `vendor.img`; `out/cp2a-system_ext.img` → `system_ext.img`; `out/stock-a17/vendor_dlkm.img` → `vendor_dlkm.img`; `out/cp2a-runtime-apex/apex/apex_payload.img` → `runtime.img`; `out/apex/nn/payload/apex_payload.img` → `nnapi.img`; `out/stock-kernel/cp2a-statsd-payload.img` → `statsd.img`. These writes are only to recovery tmpfs.
3. Run `adb shell '/system/bin/sh /tmp/tpu-stock/run.sh setup'`. Pass requires userdata `/mnt/omamobile` and every payload mount to read `ro`, stock service/logcat clients present, stock linker configuration generated, and `modprobe -D -d /vendor janeiro` to resolve. Setup does not load Janeiro or start a TPU service. Stop on any mount, label, account, linker or dependency error.
4. Start `adb shell 'dmesg -w' > logs/tpu/u700-stock-cp41.dmesg.log` and `adb shell '/stock/system/bin/logcat -b all -v threadtime' > logs/tpu/u700-stock-cp41.logcat.log`. Require both streams active before requesting the separate TPU-start approval. Under that approval, run `adb shell '/system/bin/sh /tmp/tpu-stock/run.sh start'` once. It loads stock Janeiro and starts `vndservicemanager`, Stats, Power, vendor service, Tachyon, app service and NNAPI in order, waiting for each real registration. Stop on the first error; do not add a hold, interposer, fake registration, metrics bypass or alternate graph.
5. Only if all registrations succeed, run `adb shell '/system/bin/sh /tmp/tpu-stock/run.sh client'` once with no model-info argument. Require compile return 0, execute return 0 and scalar output 6, then preserve `/data/vendor/hal_neuralnetworks_darwinn` and `/data/vendor/edgetpu/cache` as the possible real producer evidence. Any `Invalid command`, missing registration, service failure or different result is a stop-and-read-logs result, not an execution or acceptance pass. Restoring Omarchy and the required fresh NV backup after this stock boot each remain subject to the restore approval and safety rules.

## Rev 190 status (2026-11-21): complete CP41 stock boot set is verified offline

The failed stock-kernel test was a hybrid, not a valid stock comparison: it put the recovery rootfs in a temporary `boot.img` and retained Omarchy's `init_boot` and `vendor_kernel_boot`. CP41's actual `boot.img` has no ramdisk; its 2,997,911-byte generic ramdisk is in `init_boot`, while `vendor_kernel_boot` carries the 886,583-byte DTB and the stock module ramdisk.

The corrected adb-enabled recovery rootfs is now in `out/stock-kernel/cp41-vendor_boot-recovery-root.img` (sha256 `2c8ceb112f40b6c3dedb5b609da91b86144578e44e047695b07224a7e4f76ef2`). Only `prop.default` changed: `ro.secure=0`, `security.perf_harden=0`, both `ro.adb.secure` entries 0, `ro.debuggable=1`, and `service.adb.root=1`. The other 532 cpio entries and every entry's order, ownership, mode, hardlinks and timestamps are unchanged. The ramdisk uses stock's legacy LZ4 format. Rebuilding the unmodified CP41 `vendor_boot`, including its complete 64 MiB AVB-footer image, reproduced the original byte-for-byte. In the corrected image, only the two ramdisk-size fields and the AVB image size/digest changed; `avbtool verify_image` passes.

The missing CP41 companions were extracted read-only from slot A over the running Omarchy SSH connection, with both source partitions verified `ro=1` and independent remote/local sha256 reads equal. The complete staged set is:

| Image | Source | sha256 |
| --- | --- | --- |
| `boot.img` | exact `out/stock-kernel/boot_a.img`, empty boot ramdisk | `90051a8a3bcd5b5f3c21e57c8d9d2dbd1a3c3aff51febc36831cea4f5d001a3a` |
| `init_boot.img` | exact `out/stock-kernel/cp41-init_boot.img` | `c65d683331ccb82f833208a4ce3c73347a1a7731efc839a304effd5d77c604c4` |
| `vendor_boot.img` | corrected `out/stock-kernel/cp41-vendor_boot-recovery-root.img` | `2c8ceb112f40b6c3dedb5b609da91b86144578e44e047695b07224a7e4f76ef2` |
| `vendor_kernel_boot.img` | exact `out/stock-kernel/cp41-vendor_kernel_boot.img` | `30a3f5700e41d02f24eff9dc0c0e297a41fe664ab4218f2b00aae14b34659be2` |
| `dtbo.img` | exact `out/stock-kernel/cp41-dtbo.img` | `c01bb89de4b3c878c70af29dd38ba6a39fd5b66ed75330870bd29b1d6db3ba80` |

The CP41 stock module archive has 204 modules. Its mixed stock vermagic values are expected: CP2A has the same pattern, and CP41's `zsmalloc.ko` matches the boot kernel `6.1.172-android14-11-g8d0115b07367-ab16385437`; do not substitute modules or other images to force one vermagic. All three original CP41 boot companions pass AVB verification. `/tmp/kilo/stock-cp41-boot/images` holds this set with `DEVICE=cheetah`; `/tmp/kilo/omamobile-restore/images` holds the verified Omarchy rollback set. No stock boot or TPU inference has occurred.

### R90 (one owner-approved attended stock boot, then read-only recovery recon)

**Risk: high; attended, slot B only.** This stops the modem, reboots to fastboot, writes all five slot-B boot images, sets slot B active and reboots. The owner must approve that complete operation immediately before it runs. Do not use `fastboot boot`: it would not replace the incompatible companion images. Do not select any recovery-menu option, wipe userdata, write slot A, or touch NV, `devinfo`, `persist`, `efs*`, `modem*`, `vbmeta` or RPMB.

1. Confirm the staged hashes above and the rollback set. Stop the modem cleanly with `tools/phone-ssh --fresh 'systemctl stop omamobile-modem'`; its known stop failure is acceptable only when `/var/lib/omamobile/modem-up` is removed. Run `bin/omamobile fastboot` under the same approval. The screen and session restart. Stop if the modem marker remains, the phone does not reach fastboot, or the wrong slot/device is selected; do not keep sending commands to a silent phone.
2. Run `KERNEL_OUT=/tmp/kilo/stock-cp41-boot bin/omamobile flash`. This writes only `boot_b`, `init_boot_b`, `vendor_boot_b`, `vendor_kernel_boot_b` and `dtbo_b`, then performs the tool's `--set-active=b` and reboot. Its final SSH wait is expected to time out because the target is stock recovery with adbd, not Omarchy SSH. Stop immediately on any flash error, unexpected slot, repeated reset, UFS error or oops. For an approved rollback from fastboot, use `KERNEL_OUT=/tmp/kilo/omamobile-restore bin/omamobile flash`; if this development phone fell back to slot A, use the same command with `--from-slot-a` as the tool requires. After any stock Android/recovery boot, take a fresh read-only NV backup and check it.
3. Once adbd appears, run `adb shell 'id; uname -r; getprop ro.boot.mode; getprop ro.debuggable; getprop service.adb.root'`. Require uid 0, the stock kernel above, recovery mode and both properties 1; use `adb root` and wait once if adbd did not start in root mode. If there is no adbd after 90 seconds, or the phone returns to fastboot again, do not run a client: restore slot B under a new owner approval and record the failure.
4. Read `/proc/mounts` and the by-name userdata path first. Mount only userdata, read-only, with `mkdir -p /mnt/omamobile` and `mount -t f2fs -o ro,nosuid,nodev /dev/block/platform/14700000.ufs/by-name/userdata /mnt/omamobile`; if it is already mounted, do not remount it read-write. Require the `/mnt/omamobile` mount entry to contain `ro`. Any mount error or non-read-only mount stops the experiment.
5. Start `adb shell 'dmesg -w' > logs/tpu/u700-stock-cp41.dmesg.log` before any TPU module load, service or power-up. Capture the stock module/service layout and mount state for the client launcher. Use no mainline hold, setup interposer, graph substitution, synthetic DGD0 or NNAPI-protobuf model-info submission. The genuine CP2A NNAPI client may run only after its stock service dependencies and launcher are verified, with the kernel log already active. Registration alone is not inference and scalar output 6 is only the smoke gate.

## Rev 189 status (2026-11-21): debug the CP41 vendor_boot ramdisk offline

The matched A14 NNAPI service starts after building protobuf 21.7 from source and a narrow AssignDescriptors AOSP/NDK symbol alias shim, but A14 NNAPI and A14 DBA still return `Invalid command`. CP2A NNAPI also remains at error 3 with physical DWS0. No inference has run.

The temporary stock-kernel comparison did not reach a client: with exact CP41 vendor_boot/dtbo and a modified stock recovery ramdisk, the phone returned to fastboot before adbd. Slot B was restored from verified backups, and the current Omarchy/CP2A state is healthy.

### R89 (offline first, then one owner-approved boot): preserve the CP41 vendor_boot ramdisk layout

The CP41 vendor ramdisk is a full stock recovery environment with adbd and stock modules. The next task is to repack that ramdisk **in the CP41 vendor_boot ramdisk**, preserving vendor_boot v4 layout and stock module-loading behavior, rather than merely substituting it as a boot-image ramdisk. `out/stock-kernel/` has the exact CP41 kernel, vendor_boot, dtbo, backups and signed images; `/tmp/kilo/cp41-vendor-ramdisk.cpio` is the full stock recovery rootfs.

Verify the repacked vendor_boot structure offline before any boot. If stock recovery with adb root becomes available, mount userdata read-only and run the matched CP2A FC client under the stock kernel, capturing the real registration. Restore slot B afterward and take a fresh NV backup after any stock Android boot. Do not repeat empty DGD0, DWS0-as-model-info, or NNAPI-protobuf submissions. No inference has been demonstrated.

## Rev 188 status (2026-11-20): test the matched A14 firmware and NNAPI stack

The preserved A14 firmware and A14 HAL/runtime both identify changelist 539775951. This is a complete legacy alternative to CP2A's base-only type-10 failure, not a mixed-version experiment. `/var/lib/omamobile-tpu/chroot-a14` contains the A14 NNAPI service, HAL, runtime, compiler and vendor service, while CP2A remains intact in the original chroot. The CP2A firmware is preserved as `/usr/lib/firmware/updates/google/edgetpu-janeiro-cp2a.fw`; the active file is A14 (`145993a4…0b21`).

### R88 (one fresh boot, attended): A14 NNAPI fully connected

Stop the modem cleanly and reboot once. Start kernel logging before janeiro, load the A14 firmware, and start the support chain with `R=/var/lib/omamobile-tpu/chroot-a14 NO_APP=0 START_DBA=0`. Start the A14 NNAPI service with the proven real registration shim and fully qualified default instance, then run the cached FC client once. Require prepareModel success, execution success and scalar output 6. Capture `logs/tpu/u699-a14-nnapi*`; stop after one client. Restore CP2A firmware if the A14 image is rejected, and take a fresh NV backup after any stock boot (none is planned). No type-10 direct graph, DBA or synthetic DGD0 fallback. No inference has been demonstrated.

## Rev 187 status (2026-11-20): legacy type 3 needs a real populated capture

Legacy firmware analysis shows that type 3 still consumes `RegisterInterpreterModel`; it is not a bypass. Root field 0 must be present and nonempty for useful registration, and the model buffer is consumed as a 12-byte `{u64 address, u32 size}` descriptor after host translation. The two scalar meanings/accepted ranges remain unknown, and DWS0/main/executable-package bytes are separately consumed objects, not proven model-buffer contents. `dgd0-one.bin` omits the model-vector field and is unsafe as a minimal payload.

A14 emits type 3 and accepts the FC DWS0, but no known-good populated DGD0 or converter exists. An A14 inference test is therefore not justified. The remaining reliable source is a real stock capture.

### R87 (owner-approved stock recovery reconnaissance): read-only first, no wipe

R87 result: production recovery on slot A (`CP41.260831.019`) exposes adb as uid 2000 with SELinux enforcing and refuses `adb root`. No system/vendor partitions are mounted, so read-only chroot prerequisites are absent. No mount, service or client was attempted and no userdata was written. The stock-capture route remains blocked.

The owner returned the phone to slot B. After manual boot recovery, a fresh backup at `~/omamobile-backups/nv/cheetah-20261120-postrecovery-recon` was completed and every partition verified against the phone. This is the new NV reference. No inference has been demonstrated.

## Rev 186 status (2026-11-20): CP2A base VII rejects type 10; investigate legacy type 3

Firmware analysis proves that CP2A constructs the base VII dispatcher and `SingleChipGraphDriver`, but no DIVE-capable derived dispatcher/downstream handler. The base command switch accepts only types 1-7 and rejects type 10 before DWS0, registration info or scratch is examined. `LowLevelDriverImpl` slot 2 performs scalar/driver setup and does not install the missing handler. This explains all recent error-3 results; NS scratch and physical DWS0 cannot fix it.

The A14 `libedgetpu_util.so` is a confirmed legacy producer: its concrete `driver2::VirtualDevice::RegisterGraph` path accepts the FC DWS0 version and emits union selector 3. It treats public model_info as an opaque byte buffer, so it can carry a valid DGD0 without CP2A's host verifier. However, it does not produce populated registration info, and no known-good populated DGD0 exists.

The remaining gate is firmware `RegisterInterpreterModel` semantics: the two 32-bit scalars and the byte-vector content. Once those are proven, an A14-runtime legacy test is a plausible way to prove FC inference without hand-building VII commands. Do not submit type-10 graphs, change scratch, or guess DGD0 entries. No inference has been demonstrated.

## Rev 185 status (2026-11-20): test the firmware-published non-secure scratch

U697 proved clean physical-DWS0 registration still returns error 3. Firmware disassembly shows the failure is command-type validation before the more specific registration-info/graph-memory checks. Runtime, HAL and firmware are CP2A, and starting the stock app service produced no graph-layer setup.

The firmware `image_config` publishes `ns[0]`: TPU `0x12000000`, 18 MiB (`0x1200000`). The kernel installs that NS mapping, but every recent setup uses a high host IOVA instead. Earlier diagnostics also reported `dram: 0 bytes`. This makes the global-scratch choice a concrete untested setup variable, not a proven fix. `tools/edgetpu-run.c` now has compile-time `SETUP_SCRATCH_IOVA`/`SETUP_SCRATCH_SIZE` overrides; the next variant uses exactly the published NS range.

### R85 (one fresh boot, attended): NS-scratch setup then direct FC

U698 used setup readback `0x12000000`/`0x1200000` and physical DWS0 `0x82f29a00`, but returned the same error 3/`Invalid command`. The phone remained healthy and no inference ran. The NS-scratch hypothesis is closed; do not repeat it.

The next work is offline firmware `LowLevelDriverImpl`/downstream-handler initialization and the kernel/Trusty boot handoff. Stock NNAPI uses the same empty model_info, and the failure precedes the firmware's specific registration-info errors. No further graph submission or address sweep is justified.

## Rev 184 status (2026-11-20): clean FC has physical DWS0 and returns error 3

After the owner manually restored the phone, U697 ran on a clean one-minute boot with no prior TPU client. The rounded hook mapped graph physical `0x82e20000` and the command carried DWS0 `0x82e21a00`. Registration returned error 3/`Invalid command`, not Data Abort, and the phone remained healthy. This validates the page-rounded mapping fix and shows U696's abort was state-dependent. No inference ran.

Stop registration attempts. The next work is disassembly of the exact CP2A firmware check at `vii_handler_layer.cc:293` (`Invalid command`) and its input validation. Stock NNAPI also uses empty model_info, so empty DGD0 alone is not an adequate explanation. Do not change DGD0, graph bytes or allocators without evidence from this check.

## Rev 183 status (2026-11-20): phone is unresponsive after the clean-test reboot

The owner approved a fresh reboot for the rounded direct FC test. The modem stopped cleanly and the reboot was issued, but the phone did not return to SSH, adb or fastboot after several minutes. A manual Power-held restart was requested; the owner reports it is still unresponsive. **No graph command ran after this reboot.** No inference has been demonstrated.

Stop all device commands and leave the phone for manual inspection. Do not flash, erase, select recovery options or attempt further TPU work until the owner reports a responsive phone. The rounded direct client and complete FC artifacts remain staged locally and on userdata. The last verified NV backup is `~/omamobile-backups/nv/cheetah-20261119-poststock-recovery`, with all seven checks passing.

## Rev 182 status (2026-11-20): physical DWS0 substitution misses non-page-aligned graphs

The producer result also proves that stock NNAPI and cache restore use empty public model_info. Empty DGD0 is therefore not sufficient to explain error 3, and no populated DGD0 will be synthesized.

Payload comparison found a separate concrete transport bug. U640's mini command has DWS0 at physical `0x82f7dd40`; U694's FC command has high IOVA `0xffff1a00`. The FC file is 16,447 bytes (`0x403f`), but its dmabuf allocation is page-rounded to `0x5000`. `tools/edgetpu-run.c` required `m[1] == g_graph_bytes_len`, so `graph payload addr phys` never ran and DWS0 stayed unmapped for firmware. The hook now accepts the page-rounded size.

### R82 (same held boot, attended): direct FC with physical DWS0 and null public model_info

U696 ran the corrected hook: `graph payload addr phys 0x830b8000` and VII DWS0 `0x830b9a00` prove physical substitution. Registration then produced firmware **Data Abort** (response 10), backtrace `0x100CEE5C`, `0x100CF15C`, `0x100CF580`, `0xFF02E9E`, `0xFF030D6`, `0x1001857E`, `0x1001E6E4`, then `0x1000CFC6`/`0x100D2A96`. The phone remained healthy and the hold alive; no inference ran.

U696 is not a clean FC result: the same boot had already accumulated many failed NNAPI registrations, local aborts and HAL crashes. U640 mini used a fresh boot, so its error 3 and U696's Data Abort are not comparable. The backtrace enters firmware driver/scalar-context resource handling, which may be state-dependent.

### R83 (one fresh reboot, owner-approved): clean physical-DWS0 FC test

Stop the modem cleanly and reboot once. Start kernel logging before the first janeiro load, start only the support chain/hold, and run the rounded direct FC client once with null public model_info. Do not run NNAPI, DBA or any failed registration before it. Require physical DWS0 and record registration/output; stop after that one client regardless of result. A clean error 3 returns to graph/registration analysis; a clean Data Abort implicates the FC graph/registration path rather than accumulated firmware state. No inference has been demonstrated.

## Rev 181 status (2026-11-20): find the populated RegistrationInfo producer

Producer analysis established that the current compiler DGD0 is empty by construction. At `0x210e808` the HAL allocates a zeroed RegistrationInfo, passes it through `0x210f2e0`/`0x210fda0`/`0x2110e64`, but never appends interpreter entries before `0x210e9f4` serializes it. DWS0 generation is separate; its operands/operations/main subgraph do not feed this root.

`SetRegistrationInfo` (HAL `0x1509530`, util `0x77bfa0`, Tachyon `0xb4f4c`) only records model_info_scratch, parameter-array entries, model_info_address/size and registration_info in a command. It does not verify, translate or populate public model_info. The two interpreter scalars and byte-vector source remain unproven; old hand-built m15 values and DWS0-main substitution are not semantic evidence.

The next offline target is the different native producer: callers of `0x210e9f4` and code that appends to the native root's first vector before `0x211b4b0`, especially NNAPI prepareModel/cache restore. No guessed populated DGD0 or further graph submission is justified. The phone remains healthy on slot B with the TPU hold alive; the post-stock NV backup passes all seven checks. No inference has been demonstrated.

## Rev 180 status (2026-11-20): public model_info is DGD0 RegistrationInfo

Verifier/accessor analysis corrected the schema assumption. Public `RegisterGraph` model_info is a DGD0 `RegistrationInfo` flatbuffer, not an NNAPI-shaped `DiveModelInfo`. The root has field 0 `Vector<Offset<RegisterInterpreterModel>>` and field 1 nested registration entries. `RegisterInterpreterModel` has two 32-bit scalars (vtable +4/+6) and a byte vector (+8). The 63-byte protobuf fails because its first word is not a root offset.

`out/tpu/mini-fc-u8-dgd0.bin` is a valid **empty structural sample**, not a successful inference artifact. No known-good populated sample was found. The exact NNAPI protobuf descriptor is recovered, but no NNAPI-to-DGD0 conversion is established and its fields must not be projected into DGD0.

Current work is producer analysis at `libdarwinn_hal.so` `0x211b4b0` (RegistrationInfo), `0x211b660` (interpreter model) and `0x211b6f0` (nested entry), plus `SetRegistrationInfo`, to recover the scalar meanings and byte-vector producer. Do not submit the protobuf, synthesize a guessed populated DGD0, or run another graph until the producer is understood. The phone remains healthy on slot B with the TPU hold alive; the post-stock NV backup passes all seven checks. No inference has been demonstrated.

## Rev 178 status (2026-11-19): exact cache model-info section is ready for direct registration

The FC cache establishes the standalone model-info encoding without guessing: cache-header field 7 is 63, DWS0 length is `0x2600`, and the exact 63-byte `NnapiModelInfo` follows it. `out/tpu-client/fc-model-info.bin` is that blob (sha256 `24347022…5feb4`), byte-identical to U687's HAL argument.

`out/tpu-client/fc-complete-dgc0.bin` is the complete container from the DGC0 root through the trailing model info: DGD0 is at relative `0x1000`, DWS0 at `0x1a00`, and model info at `0x4000` (sha256 `74d0310a…5b858`). This matches the existing direct-HAL container format rather than passing an isolated DGC0.

`tools/edgetpu-run.c` now accepts `HAL_MODEL_INFO` and passes those exact bytes through the existing public `DarwinnApi2_VirtualDevice_RegisterGraph` model-info arguments. `out/tpu-client/edgetpu-run-mi` is sha256 `f6650579…9656d`; its dynamic dependencies and lack of TEXTREL were verified.

### R78 (one fresh TPU power-up, attended): direct FC registration with exact model info

R695 read `model info bytes 63` and passed the blob to public `RegisterGraph`, but the runtime rejected it locally with `FAILED_PRECONDITION: Flatbuffer verification failed` and aborted before a firmware registration command. This proves that public registration expects a flatbuffer, not the NNAPI protobuf. U694's firmware error 3 was produced without model info because the environment variable was scrubbed.

The next work is offline: recover the `DiveModelInfo` flatbuffer schema/accessors and convert `NnapiModelInfo` into a verifier-accepted buffer. Do not submit the protobuf again and do not synthesize another DGD0. No inference has been demonstrated.

## Rev 177 status (2026-11-19): obtain a stock known-good FC reference

U687 captured the actual prepareModel HAL arguments at the corrected post-assignment site: `x4` is a non-null 63-byte `NnapiModelInfo`, `x5 = 63`. Its input index is 0, output index 4, and all five operands have the expected types and dimensions. U690 confirmed that the downstream RegisterGraph optional model-info pair is not engaged (`x3+16` byte 0), but its other bytes are uninitialized and must not be interpreted as a pointer. Firmware reports only `vii_handler_layer.cc:293 - Invalid command`; no inference ran.

The service/HAL conversion and the exact standalone model-info encoding remain unresolved. Further guesses are not justified. The next useful reference is the identical FC model on stock Android, which is also required for the final parity gate.

### R77 result (2026-11-19): stock slot A enters recovery; no oracle

The owner approved the stock boot. The modem stopped cleanly, slot A was selected and the phone booted into Android recovery, not the full OS: `ro.boot.mode=recovery`, `ro.boot.bootreason=reboot,recovery`, build `CP41.260831.019`. No NNAPI service or FC client ran and no cache was created. Neither recovery option was selected and userdata was not erased. The stock client remains built locally as `out/tpu-client/tpu-nnapi-fc-stock` (sha256 `a9777ce2…c13c62`).

Do not factory-reset or wipe userdata to obtain the oracle. The owner approved the return to slot B; Omarchy booted on the unchanged kernel. A fresh read-only backup was taken at `~/omamobile-backups/nv/cheetah-20261119-poststock-recovery`, and `tools/nv-backup --check` passes all seven partitions. Relative to the pre-stock backup, `efs`, `efs_backup`, `modem_userdata`, `persist` and `devinfo` changed; `modem_a` and `modem_b` did not. This backup is the new reference for further work.

The stock oracle is unavailable without a working full stock OS; do not wipe userdata to obtain it. Resolve the model-info conversion offline and make no more Omarchy graph submissions until the standalone encoding is established. No inference has been demonstrated.

## Rev 176 status (2026-11-19): capture the exact model-info buffer passed to the HAL

U683's cache open failed because the cache file was root-owned. After correcting it to uid/gid 1000, U684 read the cache but `prepareModelFromCache` still returned INVALID_ARGUMENT with firmware error 3; the prepareModel fallback also returned error 3 and the HAL aborted. No inference ran. The complete temporary debugfs fix and fully qualified `ADDSVC_INSTANCE=android.hardware.neuralnetworks.IDevice/default` are required; both NNAPI registrations then return 0.

Offline disassembly of the staged service shows that offset `0x24ad8` follows the assignments `x4 = x19` (the serialized model-info pointer) and `x5 = [sp+0xa0]` (its size), immediately before the compiled-model HAL call. The earlier `0x24ad0` breakpoint was before those assignments and captured stale registers; it was not a model-info result.

### R76 (same held boot, attended): dump prepareModel HAL model-info arguments

Restart the HAL under the proven environment, resolve its executable base, and break at `base + 0x24ad8`. On the fallback prepareModel, dump `x4`, `x5` and up to 128 bytes at `x4` when non-null. Run the cached client once, preserve `logs/tpu/u687-nnapi-prepare-args*`, and stop. Do not alter the buffer or retry after the capture. No inference has been demonstrated.

## Rev 175 status (2026-11-19): test the populated FC cache, not another cache miss

U681 returned `setCaching` 0, `prepareModelFromCache` GENERAL_FAILURE on the initial miss, then `prepareModel` INVALID_ARGUMENT. It nevertheless wrote a 16,515-byte cache (`out/tpu-client/fc-cache.bin`, sha256 `b50ac77e…a2ff92`) containing a valid FC DWS0 executable with `main`, `arg0`, `arg1` and Janeiro offload entries; its DGD0 remains empty. No inference ran and the phone remained healthy.

Offline analysis of the **staged** service corrected the earlier breakpoint interpretation: `0x24648` precedes `ByteSizeLong`, and `0x24698` is the `SerializeToArray` call, not its return. The reported 112-byte serialization was not a captured result. The signed field at `0x2464c` is the model-cache FD: null model info is expected without caching, while a valid cache FD enables serialization.

### R75 (one fresh boot, attended): one prepareModelFromCache hit

U682 did not run the client: stopping the earlier hold made the kernel refuse `K1: power-up 2` in this boot, so the HAL could not initialize. This was not a cache-hit result. A fresh reboot is required and must be approved by the human; stop the modem cleanly before it.

After the approved reboot, keep the valid cache in place and repeat the exact U681 NNAPI stack once without any binary/config change. Keep `tpu-hold` alive across every client. Require `prepareModelFromCache` success, `Compilation_finish` 0, execution 0 and scalar output 6. Capture `logs/tpu/u683-nnapi-cache-hit*` and stop after this one client; no DBA/raw fallback. If it fails, inspect the cache-read status offline before any further device session. No inference has been demonstrated.

## Rev 174 status (2026-11-19): enable the stock NNAPI cache path for model info

The FC client calls `ANeuralNetworksCompilation_setCaching` with a deterministic 32-byte token before `Compilation_finish`. R74/U681 tested the initial cache miss as described above; its cache-read failure preceded creation of the cache and was not a valid cache-hit test.

## Rev 173 status (2026-11-19): dump the serialized NnapiModelInfo

R72/U679 proved the stock builder and serializer are called, returning a 112-byte model-info object. The next capture dumps that serialization at the serializer's return (`base + 0x24698`) to verify its operands and determine whether it is the buffer registration needs. This is more direct than interpreting the final options alone.

### R73 (one fresh boot, attended): serialized model-info bytes

Repeat R72 with the return-site dump. Save `logs/tpu/u680-nnapi-serialized.gdb.log` and client/kernel logs. One FC preparation only; no second session or DBA/raw fallback. No inference has been demonstrated.

## Rev 172 status (2026-11-19): correct the builder breakpoint address

U678's breakpoint was outside the mapped text due to an address arithmetic error; it captured nothing and is not a TPU result. The correct runtime addresses for this boot are `base + 0x23fc8` and `base + 0x24648`, both within the service's executable mapping.

### R72 (one fresh boot, attended): corrected builder-call capture

Repeat R71 with the corrected numeric addresses. Save `logs/tpu/u679-nnapi-builder*`. One FC preparation only; no second session or DBA/raw fallback. No inference has been demonstrated.

## Rev 171 status (2026-11-19): prove whether NnapiModelInfo is built on this path

U677/R70 reached RegisterGraph with a null model-info field in its options. The next question is whether the stock service actually invokes its `NnapiModelInfo` builder on this path. A numeric breakpoint at service offset `0x24648` (relative to the service's `0x20000` text base) will answer that directly; no further interpretation of the options is needed first.

### R71 (one fresh boot, attended): builder-call and exit capture

Repeat R66 and, after registration, capture `info proc mappings` to resolve the service base. Set a numeric breakpoint at `base + 0x24648`, then run the FC model once. Record whether the builder is called and the subsequent RegisterGraph result in `logs/tpu/u678-nnapi-builder*`. No second session or DBA/raw fallback. No inference has been demonstrated.

## Rev 170 status (2026-11-19): x3 is an options struct with a null first field

R69/U676 showed `x3` is not model-info data: its first field is null, followed by version 3 and the DGC0 pointer/size. This identifies the missing model-info slot in the registration options, but not why NNAPI left it null. The next capture dumps the 48-byte entry-5 configuration that produced this options struct.

### R70 (one fresh boot, attended): entry-5 configuration and RegisterGraph capture

Repeat R69 with breakpoints at `GetDarwinnHalFunctions+0x989c` (48-byte configuration) and `+0x99fc` (RegisterGraph). Save `logs/tpu/u677-nnapi-entry-config.gdb.log` and client/kernel logs. One FC preparation only; no second session or DBA/raw fallback. No inference has been demonstrated.

## Rev 169 status (2026-11-19): x1 is DGC0; inspect x3 as the model-info candidate

R68/U675 showed `x1` begins `d0 0f 00 00 44 47 43 30` (`0xfd0`, `DGC0`), so it is the compiled graph, not the separate model-info buffer. The separate `x3` argument is the remaining model-info candidate; `x4 = 1` is likely the interpreter count, not a byte size. No null-model-info explanation is proven.

### R69 (one fresh boot, attended): dump the x3 model-info candidate

Repeat R68 with `x/64bx` and `x/16wx` for both `x1` and `x3`. Save `logs/tpu/u676-nnapi-x3-model-info.gdb.log` and client/kernel logs. One FC preparation only; no second session or DBA/raw fallback. No inference has been demonstrated.

## Rev 168 status (2026-11-19): model-info is non-null; dump its bytes

R67/U674 proved `x1` is a live pointer with `x2 = 16384` before `RegisterGraph`, so the zero-model DGD0 is not caused by a null model-info argument. The next capture dumps the first 64 bytes and 16 words at `x1` to identify whether it is the expected NNAPI model-info serialization or another graph/cache payload.

### R68 (one fresh boot, attended): RegisterGraph model-info byte capture

Repeat R67 with the buffer dump added. Save `logs/tpu/u675-nnapi-model-info.gdb.log` and client/kernel logs. One FC preparation only; no second session or DBA/raw fallback. No inference has been demonstrated.

## Rev 167 status (2026-11-19): capture the actual RegisterGraph model-info arguments

U673/R66 reached firmware with the valid FC model but still returned `INVALID_ARGUMENT` and zero models. The stock entry-5 path passes a 48-byte configuration into `RegisterGraph`; its `x1/x2` fields are the model-info pointer/size to verify directly. No further platform or operation guessing is warranted.

### R67 (one fresh boot, attended): RegisterGraph model-info argument capture

Repeat R66 with `/root/tpu-register-args.gdb`, which breaks at `GetDarwinnHalFunctions+0x99fc` immediately before the vtable `RegisterGraph` call and logs `x1`, `x2`, `x3`, `x4`, `x5`. Save `logs/tpu/u674-nnapi-register-args.gdb.log` and client/kernel logs. One FC preparation only. Use the actual pointer/size to choose the next fix; no second session or DBA/raw fallback.

## Rev 166 status (2026-11-19): give NNAPI itself gs201, not mmio

The process match in `libpropsshim-gs201.so` covers only Tachyon and DBA. NNAPI therefore received **mmio**, not gs201, in U670. That run did not test the correct NNAPI platform. U672's metrics-only change did not fix prepareModel either. `/system/lib64/libpropsshim-nn-gs201.so` is now built with `PLATFORM_VALUE="gs201"` for NNAPI HAL and client only.

### R66 (one fresh boot, attended): NNAPI-specific gs201 and FC

Repeat R52 with the NNAPI-specific gs201 shim in HAL and client, metrics-only logger, safe interposer, real registration and int32-bias FC model (`55a8b1a3…f803`). Attach `/root/tpu-config.gdb` and record the resolver value. Require prepareModel/execution and scalar 6; any failure stops with no second session. Capture `logs/tpu/u673-nnapi-platform*`. No inference has been demonstrated.

## Rev 165 status (2026-11-19): preserve real service discovery while stubbing metrics

U671's valid fully connected model reached the same resolver value and exit. Service, compiler, runtime and HAL all match exact CP2A, and the ADD-opcode hypothesis is rejected. The remaining shim side effect is `AServiceManager_isDeclared=false` in `libnometrics-nn.so`: it hides every service declaration, not only stats, and may suppress the producer NNAPI needs.

### R65 (one fresh boot, attended): metrics-only stub with real service discovery

`tools/edgetpu-nometrics.c` now supports `METRICS_ONLY`, which omits the `AServiceManager_isDeclared` override but retains the no-op logger. Build and stage `/system/lib64/libmetrics-nn.so` with that flag. Repeat R52 with the metrics-only shim in NNAPI HAL and client, default property shim, safe interposer, real registration and the int32-bias FC model (`55a8b1a3…f803`). Capture `logs/tpu/u672-nnapi-metrics-only*`. Require prepareModel/execution and scalar 6; any failure stops with no second session. No inference has been demonstrated.

## Rev 164 status (2026-11-19): use the known-compilable fully connected smoke model

The gs201 shim changes the resolver input from 3 to 5 but still returns `DEVICE_UNAVAILABLE`, so it is not a sufficient fix. The ADD client is valid; no unsupported-ADD claim is made. Instead of continuing to interpret the resolver, use the operation the CP2A compiler is already proven to compile: `FULLY_CONNECTED`.

`tools/tpu-nnapi.c` now builds one 192-input fully connected operation with weights 1, bias 0 and no activation, expecting scalar output 6. `/root/tpu-nnapi-fc` is the new binary; the older ADD binary remains available for comparison but is not retried.

### R64 (one fresh boot, attended): fully connected NNAPI prepareModel and inference

Repeat the proven R52 environment with `/root/tpu-nnapi-fc` once. Use the default property shim first (not the failed gs201 variation). Require `Compilation_finish` 0, execution 0, scalar output 6 and `INFERENCE PASS`, with firmware execution evidence. Capture `logs/tpu/u671-nnapi-fc.dmesg.log` and HAL/client logs. Any failure stops with no second session or DBA/raw fallback. No inference has been demonstrated.

## Rev 163 status (2026-11-19): use the required gs201 platform for NNAPI configuration

Rev 162 correctly rejected the opcode interpretation. The remaining stock-specific mismatch is the platform property. Prior TPU work proved that `ro.board.platform` must be **gs201** for TPU configuration; the default property shim used by the NNAPI HAL/client returns an arbitrary fallback. The installed `/system/lib64/libpropsshim-gs201.so` (`ee915228…85ed4`) is the same mechanism that cleared the earlier DBA platform abort.

### R63 (one fresh boot, attended): gs201 NNAPI with resolver capture

Repeat R52 with `/system/lib64/libpropsshim-gs201.so` replacing `libpropsshim.so` in both NNAPI HAL and client. Keep the current correct ADD=0 client (`c300ee63…`) and the rest of the proven stack unchanged. Attach `/root/tpu-config.gdb` before the client and record the resolver value. If it changes from 3 and prepareModel completes, require execution output 3/sum 576 and firmware evidence. If it remains 3 or the HAL exits, stop without another session. Capture `logs/tpu/u670-nnapi-gs201*` and client/kernel logs. No inference has been demonstrated.

## Rev 162 status (2026-11-19): opcode hypothesis rejected; identify resolver value 3 correctly

The initial interpretation of resolver `w0=3` as a mistaken CONV_2D opcode is **wrong**. The tested client binary is byte-identical to a fresh build of current `tools/tpu-nnapi.c`, and disassembly shows `w1 = wzr` at `ANeuralNetworksModel_addOperation`: it really uses `ANEURALNETWORKS_ADD = 0` with the correct three-input form. `/root/tpu-nnapi-current` is therefore not a different model and R62 is cancelled.

The remaining fact is narrower: the prepareModel resolver receives value 3 and its jump-table entry leads to the default status-1 exit. Its `v3_1_config.binarypb` string is present in the static table but does not prove that value 3 selects that entry. No further device run is justified until the value's type and producer are identified from the caller.

## Rev 161 status (2026-11-19): validate the resolver breakpoint before the client

U667's breakpoint resolved to an unmapped address, so the client ran without the resolver capture. `/root/tpu-config.gdb` now sets the chroot sysroot/library paths and prints the resolved symbol and mappings before the breakpoint is allowed to proceed. If resolution is still wrong, the HAL remains alive for correction rather than losing another client run.

### R61 (one fresh boot, attended): validated resolver capture

Repeat R60 with the corrected command file, saving `logs/tpu/u668-nnapi-config.gdb.log`. One ADD client only after the breakpoint resolves. No second session or environment change. No inference has been demonstrated.

## Rev 160 status (2026-11-19): log the config resolver argument at prepareModel

U666/R59 recovered the exit stack. The relevant frame is the config resolver at `GetDarwinnHalFunctions+0x6864`, reached from the prepareModel path at `+0xb29c`, and its default exits with status 1. The client `libneuralnetworks.so` is byte-identical to exact CP2A, so this is not a runtime-provenance mismatch. The resolver's input value is still unknown.

### R60 (one fresh boot, attended): resolver argument and exit capture

Repeat R59 with `/root/tpu-config.gdb`, which breaks at the resolver, logs `w0`, then continues to the exit catchpoint. Save `logs/tpu/u667-nnapi-config.gdb.log` and client/kernel logs. One ADD client only. Use the actual resolver value to choose the next fix; no second session or environment change.

## Rev 159 status (2026-11-19): use a GDB command file for the exit stack

U665 reached `exit_group` again but GDB received the backslash as part of the expression and rejected it. No stack or new TPU result was obtained. `/tmp/tpu-exit.gdb` now contains the catchpoint, register dump, literal `x/128gx $sp`, `x/24i $x30-48`, and process mappings, eliminating all expression quoting.

### R59 (one fresh boot, attended): command-file exit-stack capture

Repeat R58 but run GDB with `-x /root/tpu-exit.gdb` (`/tmp` is cleared on reboot). Save `logs/tpu/u666-nnapi-exit-stack.gdb.log` and client/kernel logs. One ADD client only. Use the recovered caller return address to select the next fix; no second session or environment change.

## Rev 158 status (2026-11-19): use validated literal GDB expressions for the exit stack

U664's client ran, but the debugger command failed on shell quoting and captured no stack. A single-quoted GDB invocation has now been verified to pass `$sp` and `$x30` literally. There is no new TPU result.

### R58 (one fresh boot, attended): validated literal exit-stack capture

Repeat R57 with GDB expressions in single quotes: `x/128gx $sp` and `x/24i $x30-48`. Save `logs/tpu/u665-nnapi-exit-stack.gdb.log` and client/kernel logs. One ADD client only. Use the recovered caller return address to select the next fix; no second session or environment change.

## Rev 157 status (2026-11-19): capture the exit caller with escaped stack addresses

U663/R56 captured `exit_group` status 1 and `x30 = libdarwinn_hal.so + 0xc67170`, immediately after a `_exit(1)` thunk at `0xc67164`. The stack dump itself was accidentally expanded by the remote shell before GDB saw `$sp`, so the caller is still unknown. The thunk has many callers and cannot identify the failure alone.

### R57 (one fresh boot, attended): escaped exit-stack capture

Repeat R56 with `x/128gx \$sp` and `x/24i \$x30-48` passed literally to GDB, plus registers and process mappings. Save `logs/tpu/u664-nnapi-exit-stack.gdb.log` and client/kernel logs. Use the caller return address to identify the fatal branch. One ADD client only; no second session or environment change.

## Rev 156 status (2026-11-19): capture raw exit registers/stack instead of relying on unwind

U662/R55 still produced no usable unwind, even with the sysroot. The termination fact remains `exit_group` on the prepareModel binder thread. R662 does not change that result or justify another environment change.

### R56 (one fresh boot, attended): raw exit registers, stack and mappings

Repeat R54's pre-attached catchpoint, but on exit_group capture `info registers`, `x/128gx $sp`, `x/24i $x30-48`, and `info proc mappings`. Symbolize the return addresses offline against the chroot libraries. Save `logs/tpu/u663-nnapi-exit-raw.gdb.log` and client/kernel logs. One ADD client only. No second session or DBA/raw fallback.

## Rev 155 status (2026-11-19): prepareModel exits through exit_group; resolve its caller

R54/U661 proved the HAL termination is **`exit_group` on binder thread `binder:5767_2`**, not SIGABRT/SIGSEGV. The first backtrace was unusable because GDB lacked the chroot sysroot. No inference ran and the phone remained healthy.

### R55 (one fresh boot, attended): symbolized exit_group backtrace

Repeat R54 with `set sysroot /var/lib/omamobile-tpu/chroot` and `set solib-search-path` covering system/vendor/system_ext/bionic library directories before continuing to the exit catchpoint. Capture `logs/tpu/u662-nnapi-exit-symbols.gdb.log` and client/kernel logs. One ADD client only. Use the symbolized caller to choose the next code change; no more environment guesses or DBA/raw fallback.

## Rev 154 status (2026-11-19): attach before the client and catch the termination path

The first U660 debugger attempt missed the HAL: it had already exited before `gdb` attached, so no backtrace was captured. The client again ended in prepareModel failure. R660 is unchanged except for capture timing.

### R54 (one fresh boot, attended): catch HAL termination during prepareModel

Repeat R52. After NNAPI registration, attach `gdb` **before** starting ADD, with `catch syscall exit_group`, `catch signal SIGABRT SIGSEGV`, `continue`, and `thread apply all bt`. Capture `logs/tpu/u661-nnapi-termination.gdb.log` and the HAL/client/kernel logs. This must record either the termination stack or a live prepareModel wait stack. One client only; no second session and no DBA/raw fallback.

## Rev 153 status (2026-11-19): capture the actual prepareModel wait, not another environment guess

U659/R52 used the stock system uid/gid and confirmed the NNAPI/CompilerSpawner sockets are created. Real registration still succeeds, but prepareModel again ends in `DEAD_OBJECT` without a compiler request or fatal-signal log. Directory and uid hypotheses are now exhausted; no further service identity changes are justified.

### R53 (one fresh boot, attended): debugger capture during one ADD prepareModel

Repeat R52 exactly. After the HAL registers, run the ADD client in the background and attach `gdb` to the NNAPI HAL and its CompilerSpawner child during prepareModel. Capture `thread apply all bt` for both processes plus the client/kernel logs into `logs/tpu/u660-nnapi-backtrace*`. Stop after the backtraces and one client result; no second session and no DBA/raw fallback. The goal is to identify the blocked function before any further edit or device experiment.

## Rev 152 status (2026-11-19): use stock NNAPI uid and CompilerSpawner directory

The completed model-info trace corrects Rev 150: **DGC0 root field 2 is `dive.api.runtime_commands.ShapeInfo`, not registration model info.** Both static graphs legitimately omit it. `public_model_id` cannot populate registration, and `CompilationConfig` is empty. Stock NNAPI `prepareModel` separately constructs `NnapiModelInfo` from the original NNAPI model; the separate public `RegisterGraph` model-info encoding is not established and no synthetic buffer is justified. DGC0 field-2 experiments are cancelled.

The NNAPI producer's startup requirement is now concrete. Stock `android.hardware.neuralnetworks@service-darwinn-aidl.rc` runs the HAL as **system** (uid/gid 1000), and stock `init.gs201.rc` creates:

- `/data/vendor/hal_neuralnetworks_darwinn`, mode 0770, system:system;
- `/data/vendor/hal_neuralnetworks_darwinn/checksum_cache`, mode 0770, system:system;
- `/data/vendor/edgetpu/cache`, mode 0770, system:system.

The phone chroot already has the NNAPI directories (empty), and they are now explicitly verified as uid/gid 1000, mode 0770. A missing directory is therefore **not** a proven explanation for U652. The untested stock requirement is the NNAPI service identity: root and uid 10000 were both wrong for this path, and the compiler socket's behavior under uid/gid 1000 is the next measurement.

### R52 (one fresh boot, attended): stock NNAPI system identity and spawner socket

1. Verify the three directories in the chroot are uid/gid 1000 and mode 0770 (already present). Keep exact CP2A firmware, the hold, safe interposer, no-op metrics, real dual registration and VINTF manifest. On the fresh boot, set `/sys/kernel/debug` to `root:1000` 0710 and both `kci_*` nodes to `root:1000` 0660.
2. Start the full held chain and NNAPI HAL as **uid/gid 1000**, not root or 10000. Require real registration status 0 for both instances and a live HAL process. Run `tpu-nnapi` once with the property and no-op metrics shims; expect `Compilation_finish` 0, execution 0, 192 bytes of 3 and sum 576.
3. Capture `logs/tpu/u659-nnapi-system.dmesg.log`, HAL/client logs and CompilerSpawner/compiler-service logs. Stop on any setup/registration error, reset, UFS error, oops, service death or timeout; no second createSession and no raw/DBA fallback. This uses the original NNAPI ADD model, the proven model-info producer, not another DGC0 experiment. Acceptance gates remain unchanged.

## Rev 151 status (2026-11-19): the 20-cap acceptance model/reference is ready offline

The acceptance fixture is confirmed as 300 frames of 1280x720 at 30 fps, with 20 annotated objects/classes per frame (`coco20.mp4` `1b6a5a75…ac55`, annotations `57b7b58c…4db7`). `out/bench/detect20.tflite` (`514c3e22c622d9ca5d51f57e03661bc0152e95a0d7c77c06bcb7a365d222874b`) preserves the original 64-operator detector and changes only the FlexBuffer `max_detections` from 10 to 20. CPU LiteRT returns 20 detections on frame 0; the original capped model returned 10. `detect_raw.tflite` is the 63-operator raw backbone for TPU offload. Its CPU uint8 outputs are boxes `[1,1917,4]` (scale 0.0790278763, zero point 191) and scores `[1,1917,91]` (scale 1/256, zero point 0). The original custom postprocess runs on CPU, so stock and Omarchy can use the same decode/NMS and decoded inputs. `out/bench/post20.tflite` (`98a2af11786e41aec27b08743a1de634a99b228c90bae90abf1ce46e1d90130a`) contains only that 20-cap operator, its two external tensor inputs and the preserved anchors; raw CPU tensors through it match the full detector's classes, scores and boxes with zero difference on all 300 frames. The full 300-frame CPU reference completed with mean 17.876 ms and p95 18.651 ms. A separate 20-warmup/three-run measurement of the raw backbone plus shared post20 gave inference mean/p95 **19.427/25.052**, **18.153/20.125**, and **17.861/19.745 ms**, and full-pipeline mean/p95 **20.201/26.111**, **18.857/21.011**, and **18.542/20.435 ms**, respectively. At IoU 0.5 with per-class AP, it gives mAP **0.300** and recall **0.300** (1,800 true positives over 6,000 annotated objects; 6 of 20 classes recalled). These are CPU baselines only, not stock or TPU measurements, and no stock TPU benchmark binary exists locally yet. This does not change Rev 150: no TPU registration or inference has occurred.

## Rev 150 status (2026-11-19): stop device tests until DGC0 model info is populated

R51/U657 reached DBA firmware registration with mini DGC0 and returned error 3. Its 256-byte Command is byte-for-byte the same zero-model DGD0 as the raw DGC0 and direct-DWS0 paths: one interpreter, an empty model vector and an empty executable vector. `CompilationConfig` is an empty AIDL parcelable and cannot supply model info. Both DGC0s have root field 2 absent; field 0 is DWS0, field 1 DGD0, and field 2 is the third byte vector needed by this path. No inference ran and the phone remained healthy.

The useful service environment is now proven: exact CP2A firmware/setup, hold, safe MAP_FAILED handling, real binder registration, root NNAPI service where needed, stock mapper namespaces, and no no-metrics override in DBA or its client. Do not spend more boots on those pieces. The only next blocker is to produce the stock model-info vector in DGC0 or the exact separate model-info input. A new device test must first show offline evidence that its registration will contain a nonempty model vector. All detector/parity and reliability gates remain unchanged.

## Rev 149 status (2026-11-19): DBA createCompilation expects a compiled graph

R50/U656 restored both mapper namespaces. The client successfully delivered the model buffer, and DBA reached its parser without crashing. It returned `Invalid flatbuffer file identifier TFL3`: createCompilation expects the compiled graph, not source TFLite. This is the correct DGC0 input boundary, not another binder or mapper problem. No inference ran and the phone remained healthy.

### R51 (one fresh boot, attended): held DBA mini DGC0 compilation

Repeat R50 exactly, changing only the client input to `/tmp/mini-compiled.dgc0` (`4e4ec8fc…2546`, exact CP2A compiler output). Keep one createSession, the nativewindow-only client, the safe setup interposer, the hold and the no-client/no-DBA no-metrics policy. Require createCompilation status OK and a non-null compilation binder; record any format/registration error verbatim and stop without another session. Capture `logs/tpu/u657-dba-dgc0.dmesg.log` and service/client logs. No inference has been demonstrated.

## Rev 148 status (2026-11-19): remove no-metrics from the DBA mapper namespace

R49/U655 proved the exact client: mapper.pixel loaded and AHardwareBuffer allocation, lock, read, unlock and parcel all succeeded. DBA then died in its own nativewindow/AHardwareBuffer deserialization with `gralloc-mapper is missing`, returning client `-32`. No compilation or inference completed and the phone remained healthy.

The recovered U629 DBA service preload was the ordinary service shim set, without no-metrics. R49 added `libnometrics-nn.so` to DBA, whose `AServiceManager_isDeclared=false` override can suppress provider discovery. That addition is not required for createSession and is removed for the service as well as already absent from the client.

### R50 (one fresh boot, attended): DBA and client with stock mapper namespaces

Repeat R49 exactly, but start DBA with only `libtpuinterpose-nn.so` plus the normal service shims—**no `/system/lib64/libnometrics-nn.so`**. Keep the nativewindow-only client command unchanged. Require the mapper load in both service and client and createCompilation status OK with a non-null binder. One createSession only; any failure stops with no retry. Capture `logs/tpu/u656-dba-nometrics.dmesg.log` and service/client logs. No inference has been demonstrated.

## Rev 147 status (2026-11-19): one DBA session per held boot; use the exact nativewindow client

R48/U654 used the wrong direct-client environment and repeated the mapper crash. A later wrapper run with the correct environment followed that failed session and hit `KCI timeout`, `sw-watchdog response timed out` and a failed firmware handshake after its second setup. The hold was alive and is infinite; it did not expire. No inference ran and the phone remained responsive. All services were stopped.

The successful U629 environment is now recovered exactly: a nativewindow-only `tpu-dba-client-new` run through `/root/tpu-exec.py run`, which also sets `ANDROID_ROOT` and `ANDROID_DATA`; `/vendor/lib64/hw` in `TPU_LP`; only logstderr/SELinux/property shims in the client preload; **no mapper preload and no client no-metrics shim**. The rebuilt client is `fbb29c1710bb1caaa3818094bfdc97ea9d3beeddd62f5d04239068b722ed0231`.

### R49 (one fresh boot, attended): exact U629 client on a clean DBA session

Repeat R47's fresh held DBA startup, then make exactly one client invocation:

```sh
export R=/var/lib/omamobile-tpu/chroot
LP=/system/lib64:/system_ext/lib64:/apex/com.android.tethering/lib64:/vendor/lib64:/vendor/lib64/hw:/apex/com.android.runtime/lib64/bionic
SM="/system/lib64/liblogstderr.so /system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so"
TPU_TIMEOUT=90 TPU_LP="$LP" PRELOAD="$SM" TPU_UID=0 TPU_GID=0 \
  /root/tpu-exec-nn.py run /vendor/bin/tpu-dba-client-new compile /tmp/mini-fc-u8.tflite
```

Require the `[vndksupport] Loading mapper.pixel.so from current namespace` line and successful buffer read before createCompilation. Capture `logs/tpu/u655-dba-nativewindow.dmesg.log` and service/client logs. **No second client or createSession in this boot**, including after a client-side failure. A timeout, KCI watchdog, reset, UFS error, oops or service failure stops the experiment. No inference has been demonstrated.

## Rev 146 status (2026-11-19): DBA createSession works; client needs mapper.pixel

R47/U653 reached a valid DBA session and accepted setup with no error 9. The client then crashed before createCompilation because nativewindow could find no gralloc mapper. `/vendor/lib64/hw/mapper.pixel.so` is present (sha256 `65bc9c50ed597295452d0f531019eae9839d3283a3d549b5f070e25eb55b8aff`) but was not preloaded into the client. No inference ran and the phone remained healthy.

### R48 (one fresh boot, attended): held DBA compilation with mapper provider

Repeat R47 exactly, adding `/vendor/lib64/hw/mapper.pixel.so` first in the **client** `LD_PRELOAD` (property, SELinux and no-op metrics shims retained). Do not change the DBA service or graph. Require AHardwareBuffer allocate/lock/read/unlock before createCompilation. Capture `logs/tpu/u654-dba-mapper.dmesg.log` and service/client logs. Any failure stops with no raw fallback. No inference has been demonstrated.

## Rev 145 status (2026-11-19): return to the documented held DBA compilation path

R46/U652 fixed NNAPI discovery: the runtime enumerated default and google-edgetpu and selected the accelerator. `prepareModel` then blocked without a compiler request reaching either vendor or app service, and the HAL eventually produced `DEAD_OBJECT`. No inference ran and the phone remained healthy. That opaque compiler-spawner path is not the next place to make more changes.

The documented DBA route is now testable with the pieces U626-U629 lacked: a live hold, accepted setup, safe MAP_FAILED handling, no-op metrics and working binder services. `tools/tpu-dba-client.c` is present as `/vendor/bin/tpu-dba-client` (`41857be4be98dc0d6624e2d75bad496f5a70c6ef18fc739705477ce4a4d292cb`) and takes the original mini TFLite directly, so DBA supplies the compilation/model-info state rather than receiving a null model-info argument.

### R47 (one fresh boot, attended): held DBA mini createCompilation

1. Keep exact CP2A firmware and all verified shims. Stop the modem cleanly, `sync`, and `systemctl reboot` under the explicit authorization. Record `uname -r`, hashes and an empty power-up journal.
2. Start `dmesg -w` into `logs/tpu/u653-dba-held.dmesg.log` before `modprobe janeiro`. Apply the verified debugfs permissions and start the full stock chain with the hold, without NNAPI HAL.
3. Start thermal and allocator exactly as the chain's START_DBA branch does. Start DBA as root with the system-first library path, `TPU_GRAPH_LOW=1`, `/system/lib64/libtpuinterpose-nn.so`, the normal service shims and `/system/lib64/libnometrics-nn.so`. Require live DBA/allocator/thermal services and one held power-up.
4. Run `/vendor/bin/tpu-dba-client compile /tmp/mini-fc-u8.tflite` under `timeout 90` with the system-first client library path and property/no-metrics shims. Capture `/tmp/dba-nn.log`, the client and kernel logs.
5. **Pass:** AHardwareBuffer allocation/read succeeds and createCompilation returns status OK with a non-null compilation binder. **Fail/stop:** setup/registration error, reset, UFS error, oops, service death or timeout ends the experiment; no raw fallback or second graph. This is a compilation gate, not an inference claim. All detector/parity and reliability gates remain unchanged.

## Rev 144 status (2026-11-19): NNAPI discovery needs VINTF and both instances

R45/U651 proved the root-service gate: real registration returned **0** and `DarwiNN AIDL HAL service started` was logged. The client nevertheless waited in `findAvailableDevices` and never accessed the TPU. The chroot had no `/system/etc/vintf/manifest.xml`; stock declares `IDevice/google-edgetpu`, while the runtime was looking for `IDevice/default`.

The framework override is the exact CP2A system manifest plus only the NNAPI V4 default declaration (sha256 `5ec856dbc7112a4e089e23264f32b0b8bb70d4660b5a083803a9be4e671f1b93`). The real forwarder now publishes the original `google-edgetpu` and the added default, logging both statuses; `out/tpu-client/libaddsvcnn-dual.so` is `0484f15851d5b4dfd827ec29db54a07d95fef1be46216dd685e6fccb67e5f7f2`.

### R46 (one fresh boot, attended): VINTF-complete NNAPI ADD

Repeat R45 with the framework manifest installed, root NNAPI HAL and `/system/lib64/libaddsvcnn-dual.so`. Require both real registration statuses 0 and a live HAL process. Then run the ADD client. It must enumerate the accelerator, finish preparation and execute; if discovery still times out, stop and inspect the NNAPI runtime's VINTF selection rather than changing the TPU. Capture `logs/tpu/u652-nnapi-vintf.dmesg.log` and HAL/client logs. No inference has been demonstrated.

## Rev 143 status (2026-11-19): uid 10000 registration returns STATUS_UNKNOWN_ERROR

R44/U650 forwarded the real `addServiceWithFlags` call and returned **-1** (`STATUS_UNKNOWN_ERROR`), after setup, HAL creation and metrics succeeded. No inference ran and the phone remained healthy. The wrapper now passes `ADDSVC_INSTANCE` (`tools/tpu-exec.py`, `/root/tpu-exec-nn.py`); an attempted `/vendor/bin/env` launcher was irrelevant and failed before HAL start on its own missing `lsetfilecon`.

### R45 (one fresh boot, attended): root NNAPI service to separate registration policy

Repeat R44 with NNAPI HAL uid/gid **0** instead of 10000. Keep real `IDevice/default` registration, the hold, CP2A firmware, safe interposer, no-op metrics and debugfs permissions unchanged. This isolates service-manager uid policy from the service/TPU path. Require real registration status 0 and a live HAL process before ADD. Capture `logs/tpu/u651-nnapi-root.dmesg.log` and HAL/client logs. Any failure stops with no raw fallback. No inference has been demonstrated.

## Rev 142 status (2026-11-19): make NNAPI registration real and observable

R43/U649 passed setup, HAL creation and the metrics check, then failed only at IDevice registration. The HAL uses `AServiceManager_addServiceWithFlags` (integer status), and the older fake-OK shim both hid the real result and did not publish a usable service. The client also needs `android.hardware.neuralnetworks.IDevice/default`, not only `google-edgetpu`.

`tools/android-addsvc-real.c` now forwards `addServiceWithFlags`, logs the actual integer status, and accepts `ADDSVC_INSTANCE` to select the default instance. The staged `out/tpu-client/libaddsvcnn.so` is sha256 `daefe3a717ebcf8322776601c3ac647ce0ae124eba582be0e2dee85c8cece289`, with libc/libdl as its only dependencies.

### R44 (one fresh boot, attended): real IDevice/default registration and ADD

Repeat R43 with `/system/lib64/libaddsvcnn.so` in the NNAPI HAL preload and `ADDSVC_INSTANCE=android.hardware.neuralnetworks.IDevice/default`. Keep the hold, MAP_FAILED-safe interposer, no-op metrics logger and debugfs permissions. Do not use the fake-registration shim. Require the logged real registration status 0 and a live HAL process before running ADD. If registration fails, use the logged status to choose the next analysis; no raw fallback. Capture `logs/tpu/u650-nnapi-register.dmesg.log` and HAL/client logs. No inference has been demonstrated.

## Rev 141 status (2026-11-19): NNAPI requires a non-null metrics logger ABI

R42/U648 reached setup successfully and created the HAL. IDevice registration then aborted only on `metrics_logger != nullptr`. The original no-metrics shim makes the real logger return null; that is valid for the delegate but not for this service.

`tools/edgetpu-nometrics.c` now also overrides `GetDarwinnMetricsLoggerFunctions` with the recovered eight-entry ABI. Entry 0 returns 0 and a non-null opaque handle; destroy/log calls are no-ops returning 0. The original `AServiceManager_isDeclared` behavior is unchanged. The NNAPI shim is `out/tpu-client/libnometrics-nn.so`, sha256 `bf06deaa379ab7711a5a2d37814b561aaa19e940f20f4c2d9001bc8b565d249f`, with both exports verified and no dynamic dependencies. It is a bring-up telemetry stub, not a production logger.

### R43 (one fresh boot, attended): complete NNAPI startup and ADD execution

Repeat R42 with `/system/lib64/libnometrics-nn.so` in the NNAPI HAL preload instead of `/vendor/lib64/libnometrics.so`. Keep the MAP_FAILED-safe interposer, hold and debugfs permissions. Require successful IDevice registration and a live HAL process, then run the ADD client with the same no-op metrics shim. Capture `logs/tpu/u649-nnapi-metrics.dmesg.log` and HAL/client logs. Any failure stops with no raw fallback. No inference has been demonstrated.

## Rev 140 status (2026-11-19): the crash is MAP_FAILED scratch zeroing

U647's log actually reached `dba setup map phys 0x83023000`; the allocation and complete permissions worked. The following scratch path called `mmap` on the 1 MiB dmabuf, tested only non-null, and zeroed 1 MiB at the returned pointer. An unmappable dmabuf returns `MAP_FAILED` (-1), so the zero loop faults at `0xffffffffffffffff`, exactly the reported address. No setup command or inference occurred.

`tools/tpu-interpose.c` now maps that failure to `scratch = 0`, skips only the optional zeroing, and retains the valid scratch IOVA. The separate NNAPI build is `out/tpu-client/libtpuinterpose-nn.so`, sha256 `771a35f93a902dc410181d7c68da0b96b9356e4777cea7b04394e0302076a229`, with no `TEXTREL` entry. The three verified debugfs permission changes are still required.

### R42 (one fresh boot, attended): MAP_FAILED-safe held/interposed NNAPI ADD

Repeat R41 with `/system/lib64/libtpuinterpose-nn.so` as the first NNAPI HAL preload. Require setup status 0 and IDevice registration before the ADD client. Capture `logs/tpu/u648-nnapi-mapfailed.dmesg.log` and HAL/client logs. On failure, inspect the new stage and stop with no raw fallback. No inference has been demonstrated.

## Rev 139 status (2026-11-19): verify the complete debugfs permission fix

R40/U646 still crashed before allocation. The allocator opens `kci_payload` before `kci_lowmem`, and both were root/write-only. More fundamentally, `/sys/kernel/debug` itself is `drwx------ root:root`, so changing only the file modes cannot grant access. These were permission failures, not a firmware or allocator result.

The complete temporary fix was directly verified as uid/gid 10000 with the allocator's exact open flags: `/sys/kernel/debug` is `root:10000` mode **0710** (traverse only), and `kci_payload` and `kci_lowmem` are `root:10000` mode **0660**. The uid-10000 write opens of both nodes and read open of `kci_lowmem` pass without writing or issuing a TPU command.

### R41 (one fresh boot, attended): held/interposed NNAPI with verified debugfs access

Repeat R39, applying the three complete permission changes before starting the stock chain. Capture `logs/tpu/u647-nnapi-access.dmesg.log`. Require the hold, setup status 0 and IDevice registration before the ADD client. On failure, inspect the actual stage instead of changing another permission or rebooting blindly; no raw fallback. No inference has been demonstrated.

## Rev 138 status (2026-11-19): the uid-10000 HAL needs kci_lowmem permission

R39/U645 crashed before a setup command. The HAL log ends `Ndba setup map lowmem failed` and SIGSEGV. `kci_lowmem` is `--w------- root:root`, so the uid-10000 HAL cannot perform the interposer's low-memory allocation; root raw clients did not have this problem. No inference ran and the phone remained healthy.

### R40 (one fresh boot, attended): held/interposed NNAPI with lowmem access

Repeat R39, but immediately after `modprobe janeiro` and before starting NNAPI HAL, run `chown root:10000 /sys/kernel/debug/edgetpu/janeiro/kci_lowmem` and `chmod 0660 /sys/kernel/debug/edgetpu/janeiro/kci_lowmem`. This is a temporary debugfs permission change only. Keep the hold, CP2A firmware, interposer `e35c6f6d…5ccaf`, client/runtime and service uid unchanged. Capture `logs/tpu/u646-nnapi-lowmem.dmesg.log`. Require setup status 0 and IDevice registration before the ADD client; any failure stops with no raw fallback.

## Rev 137 status (2026-11-19): held NNAPI HAL also needs the setup interposer

R38/U644 held the island successfully, so there was no K1 refusal. The NNAPI HAL nevertheless sent an unpatched type-0 setup and failed `Setup is not done yet` / error 9 before registration. Its preload omitted the reviewed interposer. No inference ran and the phone remained healthy. The installed library is `/system/lib64/libtpuinterpose.so`, sha256 `e35c6f6d9125ad3621ed0aeb2fc7e8b01da2868acdb3d5b14fcaf8043005ccaf`, identical to `out/tpu-client/libtpuinterpose.so` and built from the reviewed `tools/tpu-interpose.c`.

### R39 (one fresh boot, attended): held and interposed NNAPI ADD

R38's procedure stands with one correction: prepend `/system/lib64/libtpuinterpose.so` to the NNAPI HAL's `LD_PRELOAD`. Keep the full chain's hold, the CP2A firmware, stock client/runtime and all other services unchanged. Capture `logs/tpu/u645-nnapi-interposed.dmesg.log` and the HAL/client logs. Require setup status 0 and successful IDevice registration before running the ADD client. On any error, stop with no raw fallback; do not repeat setup or registration in that boot. Cleanup uses live PIDs and stops the hold last.

## Rev 136 status (2026-11-19): stock prepareModel needs the hold across service startup

R37/U643 did not reach model preparation. The first NNAPI client run used the wrong service: the chain's `tachyon` is not `android.hardware.neuralnetworks@service-darwinn-aidl`, so discovery timed out without a power-up. Starting the real NNAPI HAL loaded CP2A 877631284 and powered the TPU, but without a hold its first device finalized and powered down. Its next open then hit K1 (`No more mailboxes available`), and the service aborted before registration. No inference ran and the phone remained healthy.

K1 already permits multiple clients while `power_up_count` is nonzero. The required change is therefore no driver edit: start `tpu-hold` before NNAPI HAL, as on the established DBA/chain paths. The hold takes the first power-up and keeps it while the HAL and CompilerSpawner open their mailboxes. R37's `NO_HOLD=1` was wrong for this service and is superseded.

### R38 (one fresh boot, attended): held NNAPI prepareModel and ADD execution

Risk and stop conditions are R37's. One stock NNAPI model and no raw fallback.

1. Keep the verified CP2A firmware, NNAPI client/runtime and shims. Stop the modem cleanly, `sync`, and `systemctl reboot` under the explicit authorization. Record `uname -r`, hashes and an empty power-up journal.
2. Start `dmesg -w` into `logs/tpu/u644-nnapi-held.dmesg.log` before `modprobe janeiro`. Start the full stock chain **with its hold enabled** (default; do not set `NO_HOLD`). Confirm one power-up and a live `tpu-hold`.
3. Start `android.hardware.neuralnetworks@service-darwinn-aidl` as uid/gid 10000 through `/root/tpu-exec.py daemon nn`, with the system-binder library path and shims. Require no K1 refusal, no second power-down/up cycle, and successful IDevice registration. If the service aborts, stop here.
4. Run `/root/tpu-nnapi` under `timeout 90` with the same client environment. **Pass:** accelerator `createForDevices`, `Compilation_finish` 0, execution 0, 192 bytes of 3 and sum 576 with firmware execution evidence. Any setup/registration error, reset, UFS error, oops or timeout stops the experiment; no raw fallback.
5. Stop the NNAPI HAL and all live chain PIDs explicitly (PID files may be stale), and stop the log stream. All detector/parity and reliability gates remain pending.

## Rev 135 status (2026-11-19): null model info explains error 3; use stock prepareModel

R36/U642 direct mini DWS0 also returned registration error 3 with the identical 56-byte, zero-model DGD0. No inference ran and the phone remained healthy. Its 4,800-byte graph was rounded to a 0x2000-byte mapping, so the exact-size graph hook did not substitute it; that transport detail is not the error-3 cause because the emitted registration was already empty. The corrected DMA-buf unmap path returned 0 and there was no cleanup abort, although graph substitution was not exercised.

Both compiler DGC0s omit root field 2, the model-info vector consumed by `graph_utils`. The public `RegisterGraph` third/fourth arguments supply that optional model-info buffer; `RegisterGraphWithExternalParameter` adds separate stack arguments and does not change them. The raw client passed `0,0`, so DGC0 and direct DWS0 both produced one interpreter with zero models. This is the registration boundary, not a reason to generate more DGD0 bytes or change allocators.

The existing stock NNAPI client is the correct producer. `tools/tpu-nnapi.c` builds one quantized ADD model, explicitly selects the accelerator, and calls `ANeuralNetworksCompilation_finish` (stock `prepareModel`), which generates the model-info state that the raw call lacked. The rebuilt client is `c300ee639c77f8bf7e9f6a15b1092d1254540d58daa46f95de8002c7435295f2`, identical to the phone copy. CP2A `libneuralnetworks.so` is `0c08535e…5229`; the versioned `libstatssocket.so` stub and logging/metrics shims are installed. U449's device-discovery timeout was a HAL-registration failure; the current chain registers that service.

### R37 (one fresh boot, attended): stock NNAPI preparation and one ADD execution

Risk and stop conditions are R35's. One NNAPI model/one power-up only. Do not run a raw-HAL fallback or a second client in this boot. Cleanup is by PID files, never by calling the current chain script with `stop` (it has no such action).

1. Keep CP2A firmware `52c1ccc…ded7c3`, client `c300ee63…5295f2`, and runtime `0c08535e…5229`. Stop the modem cleanly, `sync`, and `systemctl reboot` under the explicit authorization. Record `uname -r`, hashes and an empty power-up journal after boot.
2. Start `dmesg -w` into `logs/tpu/u643-nnapi-add.dmesg.log` before `modprobe janeiro`. Start the full stock chain with `NO_HOLD=1` (app/compiler services included, no DBA and no hold). Require no power-up before the client.
3. Run `/root/tpu-nnapi` under `timeout 90` with `/system/lib64:/vendor/lib64:/apex/com.android.runtime/lib64/bionic` in `LD_LIBRARY_PATH` and `/system/lib64/liblogstderr.so /vendor/lib64/libnometrics.so` in `LD_PRELOAD`. Capture stdout/stderr and kernel/firmware output.
4. **Pass:** `createForDevices` selects the accelerator, `Compilation_finish` returns 0, execution returns 0, all output bytes are 3 and sum 576, and the log proves accelerator execution rather than CPU fallback. **Fail/stop:** any setup/registration error, reset, UFS error, oops or timeout ends the experiment. Record the produced model-info/registration path offline; no second power-up.
5. Stop vendor PIDs from `$R/run/*.pid` and verify no service remains. ADD is only a transport smoke test. Mini-FC, production registration, all detector/parity gates and three cold boots remain pending.

## Rev 134 status (2026-11-19): DGC0 emits zero models; try direct DWS0 once

R35/U641 ran on fresh kernel `7.3.0-rc6-omamobile-push1-g22583842f54d` with exact CP2A firmware `52c1ccc…ded7c3` (reported version **895567958**), the CP2A HAL/compiler, and mini DGC0 `4e4ec8fc…2546`. Setup succeeded; registration returned error 3 and no inference ran. The phone remained healthy with no reset, UFS error or oops. An accidental invocation of the older on-phone chain script's unsupported `stop` action restarted the chain; the kernel refused that second power-up. Its PIDs were stopped and no second firmware load occurred.

The captured Command is valid at the top level (type 3). Its nested DGD0 is 56 bytes and contains one interpreter whose model vector is empty, plus an empty executable vector. The production U636 capture has the identical DGD0 layout and also zero models. This explains the common registration failure without blaming graph provenance or allocation. DGC0 is a compiler cache wrapper whose placeholder DGD0 is not populated by this raw API path. The HAL separately accepts raw DWS0. `out/tpu/mini-fc-u8-dws0.bin` is exactly the embedded mini DWS0 (4,800 B, `8df792031392fad53f80b206bd1eae71c4173e275822b78c3a3aaee9e7751454`), so testing that parser path does not invent a graph or metadata.

The cleanup abort is independently understood: the HAL uses `EDGETPU_UNMAP_DMABUF` = `0x4028ed12`, but the client restored the original IOVA only for `EDGETPU_UNMAP_BUFFER` = `0x4020ed04`. `tools/edgetpu-run.c` now handles both; the rebuilt Android client is sha256 `49900035efe9fd7c6d7cfb7b9e29faed130bc329a2f986c4c72552bc2ddaf77f` and has no `TEXTREL` entry.

### R36 (one fresh boot, attended): direct mini DWS0 registration and inference

Risk and stop conditions are R35's. Only one graph and one power-up are allowed. Do not retry DGC0 in this boot and do not alter the graph, firmware, HAL, scratch geometry or allocator to answer a failure.

1. Preserve CP2A firmware `52c1ccc…ded7c3`. Install the rebuilt client as `/vendor/bin/edgetpu-run-new-dmabuf` in the chroot and the exact raw graph as `/tmp/mini-fc-u8-dws0.bin`; require their hashes above. The current checked-in chain script has no `stop` action: use it for startup only and clean up by PID files.
2. Stop the modem cleanly, `sync`, and `systemctl reboot` under the same explicit authorization. After boot, record `uname -r`, firmware hash, CP2A HAL/compiler hashes and no earlier power-up. Start `dmesg -w` into `logs/tpu/u642-dws0-mini.dmesg.log` before `modprobe janeiro`, then start only the no-hold/no-app vendor chain.
3. Run `/vendor/bin/edgetpu-run-new-dmabuf halcall infer 25 /tmp/mini-fc-u8-dws0.bin` under `timeout 75`, with no `HAL_SECOND_MODEL`, DBA or second graph. Capture stdout/stderr and kernel/firmware output.
4. **Pass:** registration returns a graph, the emitted registration has a nonempty model vector, and `[1,2,3,4]` produces 6 with no reset, UFS error or oops. **Fail/stop:** error 3 or any stop condition ends the experiment; compare the new nested registration payload offline. No second power-up.
5. Stop vendor PIDs directly and verify no processes remain. The acceptance gates and separate production-graph cold boot remain unchanged.

## Rev 133 status (2026-11-19): exact CP2A provenance is established; test the matched firmware

Offline analysis corrected U172's provenance interpretation. The compiler called "tegu-only" is also shipped by cheetah CP2A.260705.006: the compiler dumped directly from that factory vendor image is byte-identical to the active compiler (`a302ab50…21c2f`, 68,651,120 B). The original CP2A HAL is `edf6abf…630405` and, like the compiler and both DGC0 candidates, carries changelist **877631284**. The raw U638 failure is from CP2A `file.cc:347`, while the firmware loaded by the kernel is CP3A **925724637**. The separate DBA runtime is older **539775951** and is not a compatible registration oracle for these graphs.

The exact CP2A firmware was independently dumped from the factory image's `/firmware/google/edgetpu-janeiro.fw`: 1,038,272 B, sha256 `52c1cccdf0e243d12fbc9f3b3911fe9c780a11d9a5bfda61744c7c3fdaded7c3`. The phone's existing `.cp2a` backup is mislabeled: it is the older 985,344 B `145993a4…` image. Do not use that backup as CP2A. The active phone firmware is CP3A `7ea9100f…`; the next test changes only that firmware file in userdata, with the CP3A copy retained for rollback. No slot image is involved.

The matching CP2A HAL accepts DGC0 and DWS0 at `0x14f0fa0` and `0x14f10c0`. Its DGC0 verifier (`0x14fbe1c` -> `0x14fbf20`) checks the root table and, when present, nested fields at vtable offsets 4, 6, 8 and 18, scalar widths u32/u64/u64/u32 at offsets 10/12/14/16, and their nested structures. The loader then requires the root field at offset 10 to be at least 8 (`0x14f101c`-`0x14f1024`). This is structural evidence for the existing compiler-produced graphs, not a registration claim. No new flatbuffer was generated and no inference has run.

### R35 (one fresh boot, attended): CP2A mini registration and inference

Risk: medium; this is the boot's only TPU power-up and can wedge the island. Stop on a reset, a silent phone, any UFS error, oops, firmware data abort, or another registration error. Do not change the allocator, binder, graph address or graph bytes to answer a failure. Rollback is to restore the retained `.cp3a` firmware before the next ordinary boot; there is no slot or NV write.

1. **Read-only baseline:** confirm kernel `7.3.0-rc6-omamobile-push1-g22583842f54d`, `omamobile-tpu` masked/inactive, `kci_lowmem` present, and the current boot's prior power-up. The current boot is spent, so do not open the HAL again before rebooting.
2. **Stage exact CP2A firmware in userdata:** copy `/tmp/kilo/edgetpu-janeiro.cp2a.fw` to `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw.cp2a-260705006`, require sha256 `52c1ccc…ded7c3`, then copy it over the active `edgetpu-janeiro.fw`. Keep the existing `.cp3a` (`7ea9100f…`) and mislabeled `.cp2a` (`145993a4…`) files untouched. Verify all three hashes.
3. **Fresh boot:** stop `omamobile-modem` and wait for its clean-stop marker handling, `sync`, then `systemctl reboot` under the continuation prompt's explicit reboot authorization. Do not use `reboot-to`, flash, or change a slot flag.
4. **Precondition gate:** record `uname -r`; require the active firmware hash `52c1ccc…ded7c3`, original CP2A HAL `edf6abf…630405`, compiler `a302ab50…21c2f`, and mini graph `4e4ec8fc…2546`; verify `kci_lowmem` exists and this boot's journal has no earlier power-up. Require the reviewed client string `graph payload unmap restored iova`.
5. **Capture before power:** start `tools/phone-ssh --fresh 'dmesg -w' > logs/tpu/u640-cp2a-mini.dmesg.log` before `modprobe janeiro`. Start only `R=/var/lib/omamobile-tpu/chroot NO_HOLD=1 NO_APP=1 sh /root/tpu-chain-exec.sh`; do not start DBA or a hold client.
6. **One graph only:** run `edgetpu-run-new halcall infer 25 /tmp/mini-compiled.dgc0` under `timeout 75` with the vendor/system/bionic library path. Do not set `HAL_SECOND_MODEL`, do not substitute DWN1, and do not run the production detector in this power-up.
7. **Pass:** the firmware is the CP2A build (record its reported numeric version and build label), setup succeeds, registration returns a non-null graph with one input and one output, and the client prints `inference output 6 expected 6` and `INFERENCE PASS`. Capture client stdout/stderr and the complete kernel/firmware result.
8. **Fail/stop:** error 3, setup error 9, an abort, or any stop condition ends the experiment. Return to CP2A schema/setup analysis; no second client or second power-up in that boot. A mini pass is only a transport smoke gate. The production graph gets a separate fresh boot, and all Rev 128 detector and reliability gates remain unchanged.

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

**Objective and acceptance:** a scalar mini-FC pass is only a transport smoke test. Completion requires the real detector path on a frozen 1280x720 workload with about 20 independently labeled objects, using `ssd_edgetpu.tflite` (`max_detections=20`) or `detect_raw.tflite` with shared postprocessing; `detect.tflite` is capped at 10 and cannot qualify. Report inference and full-pipeline mean/p50/p95/p99/FPS, offload/fallback, mAP and recall. Target sustained 30 FPS with full-pipeline p95 <=33.33 ms. Run 20 warmups and three 300-frame measurements, a 30-minute soak, ten consecutive correct invocations, and three cold-boot passes.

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
Register `ssd_edgetpu.tflite`'s embedded executable or the raw detector backbone, prove actual TPU offload rather than CPU fallback, and implement resize/input copy/output copy/postprocessing with a 20-detection ceiling. Produce CPU/reference tensor comparisons before measuring video.

### R32 (offline/on-device replay, 3-8 h): RegistrationInfo schema recovery and raw type-3 (fallback R27)
- Use util/HAL litebuf type strings and builder code to recover minimum `RegistrationInfo`/`RegisterInterpreterModel` fields required by HAL parser (num_interpreters, per-interpreter model/executable/buffer refs).
- Synthesize candidate RegistrationInfo for mini graph/full graph and attempt HAL registration path first (safer than firmware crash loops), then raw VII type-3 only if schema/addresses are defensible.
- Stop immediately on verifier failures or firmware abort/reset patterns (see facts/do-not-repeat).

### R34: packaging and service integration
- Integrate the proven path into `omamobile-tpu`/device services with boot sequencing, power ownership, safe suspend/resume behavior, logs, and an inference self-test.
- Keep capability reads separate from power-up. Prevent competing clients and stale graph/buffer handles; ten invocations and three cold boots must pass without IOMMU/firmware errors or silent CPU fallback.
- Update `TPU-STATUS.md`, `TPU-HISTORY.md`, `prompt.md`, package docs/scripts, and the stable-base evidence.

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
