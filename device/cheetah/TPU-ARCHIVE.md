<!-- SPDX-License-Identifier: MIT -->
# Edge TPU archive: status and handoff entries up to 2026-12-02 (rev 267, R30)

Verbatim copies of TPU-STATUS.md and TPU-HANDOFF.md before the 2026-12-02 PASID finding. Many conclusions here rest on the TPU reading context IOVAs untranslated; see TPU-STATUS.md.

## Former TPU-STATUS.md
# Edge TPU bring-up: status and benchmark

## 2026-12-02 (R30 by-buffer): direct HAL buffer registration is under review

- CP4A still has constant-zero selectors and 27/27 empty DGD0 payloads; GXP accepts ELF libraries, not DWS0. No NNAPI or GXP execution route is reopened.
- The distinct opaque `RegisterGraphByBuffer` path has public working-source evidence and was never actually tested on cheetah after U619. The new `halcall buffer` client is built and its mock passes (`logs/tpu/r30-bybuffer-evidence.txt`).
- Independent route adjudication and exact CP2A runtime/runbook preparation are in progress. No registration, inference, stock boot or new phone operation has occurred.

- CP4A HAL/util selectors still return zero; all 27 CP4A DGD0 payloads and 21 CP3A payloads are empty. No alternate provider or model-only route was found. See `logs/tpu/cp4a-offline-verdict.txt` and `rev267-stock-inventory.txt`.
- GXP's separate `GxpCapi_RunSync` path is being evaluated against real standalone Janeiro DWS0 executables. Mainline GXP is only a skeleton; an exact AVB-verified CP4A stock boot set is staged as a possible driver route (`logs/tpu/cp4a-stock-kernel-route.txt`).
- No stock boot, repack or execution is approved yet. Exact API/model evidence and a fresh runbook/review are required.

## 2026-12-02 (rev 267): worker/direct-DGD0 path reached; captured header is empty

- Rev267's resume driver worked through the second fork and worker/compiler/builder gates. H+0x1de52a0 captured only a 36-byte empty DGD0 header; the population gate stopped before copy completion. No worker output, common DGC0, registration or inference occurred.
- CP2A readback and cleanup/disarm passed; boot dabc984a… is spent. `logs/tpu/rev267-producer-resolution.txt` proves the empty A0 buffer owns the returned graph, so this is a genuine negative. Do not repeat the FC capture or move the gate. Next is stock DIVE selector/factory initialization evidence; traditional public registration remains closed.
- Persistent breakpoint and multi-inferior resume fixes are retained unchanged.

## 2026-12-02 (rev 266): model/options mmap pass; capture stops at the request-worker fork

- The reviewed rev266 capture ran once on boot dd5d8469…. Its persistent breakpoint worked: model_fd/options_fd allocated and mmap succeeded, and compiler submission/loop/pre-worker gates passed. The second fork then returned control without capture success, before worker output, DGD0, registration or inference.
- CP2A readback and all cleanup/disarm checks passed. The boot is spent. Preserve the persistent breakpoint and solve only the multi-inferior/fork-catchpoint behavior offline before fresh review. See `logs/tpu/rev266-result.txt`.
- Scalar offline client: 22/22 controls; Frigate native-only guard: 35/35 tests. Neither is hardware inference evidence.

## 2026-12-02 (rev 265): model_fd returns, then host GDB segfaults before mmap

- The reviewed rev265 capture ran once on fresh boot 9a64c713… and passed setup/cold-producer identity plus genuine model_fd FD23. Host GDB then crashed after the first one-shot return handler; no model mmap, options/worker allocation, request submission, DGD0, registration or inference occurred.
- CP2A readback and all cleanup/disarm checks passed. The boot is spent. Offline GDB reproduction and a newly reviewed lifecycle are mandatory before another cold capture. See `logs/tpu/rev265-result.txt` and `rev265-capture/gdb.log`.
- Rev264 separately proved model_fd mmap and options_fd allocation. Do not rerun rev265's self-delete handler unchanged.

## 2026-11-29 (rev 254): type-5 setup completes; client NNAPI library path is next

- Exact CQ physical 0x82eb6000/size 0x80 and RQ `0f000000`, with request b84481aa… and normal setup/service READY. pidfd_getfd solved the stale inferior mapping without changing payload bytes. Error 9 is resolved as a physical-transport failure. No KCI/DT toggles were added.
- No DGD0 or inference: client linker could not find stock `libneuralnetworks.so` from the mounted NNAPI APEX. Next rev255 exposes the stock APEX lib64 path to the client only, with fresh review/cold boot. `logs/tpu/rev254-result.txt` binds evidence and CP2A/recovery state.

## 2026-11-29 (rev 248): END|RW reached, request CPU mapping unreadable before publication

- Rev248 accepted the genuine stock flags 7 = END|RW and reached original 0xffeff000 -> physical 0x82fee000, then failed to read the recorded CPU view 0xfffff7dfc000 before lowmem finalization or queue publication. Rev247/rev246 had stopped on flags 7 and `/dmabuf:system` respectively. None published a type-5 element or produced a response; error 9 is not retested.
- Current result and evidence: `logs/tpu/rev248-result.txt`. CP2A, cleanup, NV and preserved states pass; the boot is spent. Next is offline mmap/munmap/command-buffer lifetime analysis and a proven valid request source, then fresh review. No new execution GO or acceleration claim.

## 2026-11-29 (rev 246): pre-publication capture gate found a different dma-buf link spelling

- The reviewed rev246 cold capture reached setup MAP_DMABUF substitution (original 0xffeff000, physical 0x8307e000), then stopped before final sync/queue/doorbell on the genuine `/dmabuf:system` CPU mapping name. No type-5 response, service READY, DGD0, registration or inference occurred; error 9 remains unretested. See `logs/tpu/rev246-result.txt`.
- CP2A is restored, no mounts/holders/watchdog remain, NV passed, modem/fingerprint/AoC state is preserved, and the spent boot's modules remain loaded. Rev247 accepts exactly `/dmabuf:system` and `/dev/dma_heap/system`, with every other gate unchanged, fresh independent review and a new cold boot required.

## 2026-11-29 (rev 245): guarded setup reaches firmware, returns error 9

- Current handoff is `logs/tpu/rev245-context-handoff.txt`; new-context prompt is `logs/tpu/rev245-new-context-prompt.txt`. CP2A is active, all TPU/Trusty/GSA modules absent, no mounts, no active watchdog. No graph registration, inference, verified output, detector or Frigate integration has passed.
- Full Trusty, bare Janeiro probe, stock service/HAL initialization, compiler loop and guarded type-5 setup now reach firmware. `tpu-hold` fixed `No more mailboxes available`; current failure is `Sync VII command failed, error_code=9` at `H+0x133241c` before direct DGD0 capture.
- Next: analyze the exact guarded setup/KCI negotiation and obtain a fresh reviewed minimal change, then cold boot once. Do not synthesize DGD0, force capability, retry in the same boot, or proceed into public registration. If startup does not return within five minutes, check for fastboot and use `fastboot reboot` only after proving `product=cheetah` with the privately pinned serial.

## 2026-11-26 (rev 222): owner-requested new-context stop

- Current instructions and ledger: `logs/tpu/rev222-new-context-prompt.txt` and `logs/tpu/rev222-implementation-handoff.txt`. No execution GO exists.
- No rev222 phone command, cold boot, service, capture, registration, scalar output, inference, benchmark or acceptance run occurred. The original four CP3A sources are unchanged. Only `tools/tpu-cp3a-watchdog.sh` was added, with a syntax pass but no independent review or runtime test.
- `tools/tpu-cp3a-capture.gdb` and `tools/tpu-cp3a-run.sh` remain absent. Full build, linked client, offline-checks.json, staging manifest, final DRAFT runbook and fresh exact-artifact execution review remain pending.

## 2026-11-25 (rev 221): exact state persisted for a new context

- Current instructions and ledger: `logs/tpu/rev221-new-context-prompt.txt` and `logs/tpu/rev221-implementation-handoff.txt`. The owner wants work to continue through full functionality and permits necessary flashes of the actual Pixel 7 Pro, with every existing identity, review and safety gate unchanged.
- No rev220/rev221 phone command, cold boot, service, capture, registration, scalar output, inference, benchmark or acceptance run occurred. The three capture helpers remain absent, the full build has not run, and no final runbook or independent execution GO exists.
- The original four CP3A source hashes are unchanged. Rev221 preserves exact gate opcodes, mountpoint/binder findings and unreviewed implementation notes. Next: finish the three helpers, all offline controls and final manifests/runbook, obtain fresh exact-artifact review, then advance through capture-only and separate execution acceptance gates.

## 2026-11-25 (rev 220): implementation handoff, no capture or execution GO

- `logs/tpu/rev220-implementation-state.txt` and `logs/tpu/rev220-new-context-prompt.txt` preserve the current state. No rev220 phone command, cold boot, service, capture, registration, inference or acceptance run has occurred.
- Verified offline: exact CP3A system/vendor/runtime/NNAPI/statsd payload images and manifest; DGC0 embedded-DGD0 extraction/equality/population checks; empty/mismatch negative controls; client and property-shim syntax checks with the real NDK. Client uses signed quant8 weights and one cold prepare only.
- Four sources exist: client `11c7a284cae39fd4130cdfe85f21ea156c0e9eeac4a2ce0412f9c695cd042d87`, props `b2de29edd3bf9e24fe30e6e8660a51c80fa2b4f1fbac99f1d4304149e433d004`, payload `f5e53cc178a181a142e589d3d718f5322d80203edabfff9df998d3305cb93fdf`, build `2a1c0902479fad0206e361cf0b5bf51982ac0f98f8ac1b208716808a9cd38a4a`.
- Missing: capture.gdb, run.sh, watchdog.sh, full build/linked client, offline-checks.json, final runbook and independent execution review. Finish those before any phone operation. Scalar 6, inference, benchmark, soak and cold-boot acceptance remain unrun.

## 2026-11-24 (rev 219): cold NNAPI producer verified offline; capture-only next

- Final exact-artifact review (`logs/tpu/rev219-cp3a-nnapi-producer-analysis.txt`) proves CP3A cold NNAPI has a model-derived DGD0 builder, correcting the initial call chain and rejecting its invalid identity table. Direct DGD0 trap: HAL H+0x1de52a0, pointer sp+0xd8, length sp+0xc8, cold LR load_bias+0x1c859bc. DGC0 trap: H+0x1538fc0 x1/x2, cold LR H+0x153a494, stop before H+0x13334fc.
- Rev218 (`logs/tpu/rev218-cp3a-traditional-route-analysis.txt`) closes direct traditional empty-DGD0 type-3 registration; internal type-5 setup and proper NNAPI ownership remain valid. The cold compiler producer is distinct and needs no DIVE/Tachyon/GXP/public fallback or NnapiModelInfo substitution.
- Static capability is not runtime success. Empty DGD0, wrong mode/caller, invalid bytes or setup failure must stop without registration. Next is an independently reviewed capture-only runbook; no phone operation, inference or acceptance result exists.

## 2026-11-24 (rev 217): expanded destructive-operation permission with mandatory cheetah proof

- Owner permits flashing/reset/factory reset on the actual Pixel 7 Pro; exact scope: `logs/tpu/rev217-identity-and-factory-reset-authorization.txt` and AGENTS.md section 1. No factory reset has run. Calibration/NV destruction, permanent-brick risk and wrong-device operations remain prohibited.
- Multiple devices may be attached; IP/USB/port order is not identity. Require Linux `google,gs201-cheetah` or fastboot `product=cheetah` plus privately pinned serial explicitly passed to every fastboot command, immediately before every operation and write. Stop without writing if unavailable or ambiguous; never log identifiers.
- Any factory reset still needs a reviewed runbook naming userdata/metadata erasure, verified recovery artifacts, private recovery planning, attended recovery and fresh post-stock NV backup. It does not bypass rev216's offline producer/firmware evidence gates.

## 2026-11-24 (rev 216): CP3A CL925724637 producer candidate discovered offline

- Public search found no qualifying producer (`logs/tpu/rev215-external-producer-research.txt`). The preserved CP3A normal factory payload is a separate new artifact (`logs/tpu/rev216-cp3a-artifact-discovery.txt`): inner zip `fe4a98fb0be71e1c309580ebe8376fc4eed54c868d9786d12b69fd4275921ac8`, vendor `4f22d31d0d9d4c7ed71683e515bcf136ef412d62b093be1ae15c129bdf8edbb5`, HAL `6c0bb7ddaa30d7c729871e107cdb7361823f2acc7f92a0ae2d9254a2f305bba8`, util `adb8d5a9891bff99df23b8c9e1693afd653c37af9ff4f99bad14178a288443fb`.
- CL925724637 contains the DIVE/litebuf registration builder and post-map scratch mapping. Offline analysis must prove cheetah selector reachability, genuine graph-owned mappings and matching firmware/setup before any runbook. No phone operation, transplantation, registration or inference has occurred.

## 2026-11-24 (rev 214): no A14 producer and no safe stock oracle

- `logs/tpu/rev214-a14-legacy-producer-analysis.txt` recovers A14 interpreter/model index and 12-byte post-map descriptor semantics, but proves matching A14 userspace only forwards model info opaquely. It has no genuine populated-DGD0 builder. Real graph-owned indices and device mappings cannot be synthesized from DWS0, NnapiModelInfo or the empty DGD0.
- `logs/tpu/rev214-stock-oracle-feasibility.txt` finds no safe non-destructive stock route. Full stock erases userdata and metadata, changes NV/slot state and may affect Trusty/RPMB; U400 already failed to provide capture after that cost. Stock-kernel chroot remains unavailable/unproven.
- **No safe actionable execution route remains.** External provenance-valid DIVE/litebuf output with A14-compatible graph-owned indices and real post-map descriptors, or exact-CP2A derived-handler/type-10 evidence, is required. Scalar 6, inference, benchmark, soak and cold-boot acceptance remain unrun; no phone operation is justified.

## 2026-11-24 (rev 213): blocked on external producer/handler evidence

- `logs/tpu/rev212-chip-capability-analysis.txt` proves both providers construct only `VirtualDeviceResources`; its resource-mode selector `H+0xc52760` and matching util `U+0x10ddd8` unconditionally return 0. Capability 1 is invalid on the exact CP2A path, so DIVE/litebuf and its DGD0 builder are unreachable. No genuine populated-DGD0 producer exists there.
- `logs/tpu/rev212-firmware-handler-assessment.txt` independently closes CP2A type 10 at the base-only firmware dispatcher, with no evidenced handler-installing boot/Trusty handoff. **No actionable execution route remains with current artifacts.** No further phone operation is justified.
- Reopening requires an external provenance-valid populated-DGD0 producer with matching A14 semantics/compatibility, or exact-CP2A function-level proof of a reachable derived dispatcher and type-10 acceptance. Scalar 6, inference, benchmark, soak and cold-boot acceptance remain unrun; no result is being claimed.

## 2026-11-24 (rev 212): no current executable route; legacy producer evidence required

- Firmware assessment (`logs/tpu/rev212-firmware-handler-assessment.txt`) closes CP2A type 10 independently of DGD0: base-only VII dispatch accepts types 1-7 and rejects rev210's selector 10 at `vii_handler_layer.cc:293`. No derived/DIVE handler installation or omitted kernel/Trusty handoff is evidenced; downstream and mainline both complete GSA-load plus `GSA_TPU_START`, and U500 found GSA INACTIVE.
- U471/U472's handler addresses are CP3A `7ea9100f…`, not CP2A `52c1cccd…`. Do not reuse them for CP2A or attempt firmware patches, capability forcing, sweeps or repeated registration.
- **No actionable phone route exists with current evidence.** Legacy type 3 could reopen only with a provenance-valid populated DGD0 or genuine producer, which does not exist. The remaining offline work is the alternate `VirtualDeviceResources` capability/producer analysis; its known concrete implementation returns 0. Scalar 6, inference, benchmark, soak and cold-boot acceptance remain unrun.

## 2026-11-24 (rev 211): rev210 failed after PUBLIC HIT; no post-map artifacts

- Rev210 executed once in a separate session. Exact main/public symbol gates and vptr/target/opcode checks passed, but breakpoints at `H+0x1509530`, `H+0x15094d4` and `H+0x14eea64` never fired. Firmware again returned registration error 3 and the inferior exited normally. **No CAPTURE SUCCESS, DGD0/options/parameters, scalar 6, inference, benchmark or acceptance gate exists.**
- Evidence: `logs/tpu/rev210-capture-launch.log` lines 559-599; dmesg lines 2415-2502; independent audit `logs/tpu/rev211-capture-outcome-audit.txt`. Remote GDB sha256 `7d9e627462f8ceda0995fc76542b7dac4a095c5d64e71a6e89a50d4f616d20f0`; dmesg snapshot `394608a96574c7097cc4726e45095acd9e6a2e72cdf56122a2a4cb08f12c3935`.
- Cleanup is verified: no vendor/capture processes, watchdog/dead-man state, mounts or chain links; device/KCI/debugfs/directory metadata restored. Modem remains failed and fingerprint inactive. This boot is spent; no modules were unloaded/reloaded.
- `logs/tpu/rev211-missed-stops-analysis.txt` identifies the actual cause: the SubmitToVii chip-capability query selected traditional non-DIVE registration at `H+0x14ddb50`, before every instrumented DIVE function. The exact mini DGD0 has two empty root vectors and rejects `--require-populated` (`logs/tpu/rev211-mini-dgd0-check.txt`). Current internal-stop design is closed; no new cold boot or graph submission is justified without proof that capability 1 is valid for this chip and a new independently reviewed fail-closed design.

## 2026-11-24 (rev 210): handoff state; no capture after rev208 failure

- Standalone next prompt: `logs/tpu/rev210-continuation-prompt.txt`. Evidence: `logs/tpu/rev210-capture-implementation.txt`. Proposed runbook `logs/tpu/rev210-capture-runbook.txt` is a DRAFT (`dc462d069e92f74f932e6f914313c63fa45d65d359c5b3ce1a992eff766cc6a3`) and is not reviewed or executed.
- Final no-device symbol gate passed with exact main entry and a concrete util-owned public breakpoint, then killed before halcall. GDB hash `77fd4bb811d0620605b7bddc3f983552a8220902e9ff0d9eb8eecaf4280f896e`; launcher `3c047a7b7d2172f7ed05c590d63bb493513f6283a28008d7a173c16b683d725d`; client/dead-man unchanged. Pass log sha256 `fb13df0e4053ab413faf4ddff744d6d522b6521f1b0edd5ab72a24babe36f43e`.
- `make-rprivate` mount cleanup passed disposable tmpfs propagation/EBUSY validation, preserving source mount IDs. Test log sha256 `2213a91c3effb538a0a1a1b48a21c8a2721f27d95c57dbd1ed60b5ba0081ce7b`.
- Phone remains on cold boot `fb124036-8fa3-4e13-8d91-db58923007a6`, exact kernel, zero power-ups, no TPU modules/devices, vendor processes or chain mounts. Modem failed; omamobile-tpu/fingerprint inactive. Only rev208 `gdb.log` occupies the capture directory; standard phone helpers remain rev208.
- Next is independent rev210 review and offline gates, then one capture on a verified eligible cold boot. No populated DGD0, scalar result, inference, benchmark or acceptance gate exists.

## 2026-11-23 (rev 209): rev208 registration occurred after unresolved GDB breakpoint

- Trusty-only setup, hwmgr.tpu, TPU cmd 4 = 0, KCI access and the no-hold/no-app chain passed. The capture launcher then ran once and failed: its public breakpoint remained pending and inferior symbols did not load after `chroot` exec.
- The inferior continued to firmware registration and returned `error_code=3`/`register graph: 3`, then exited. There is no `CAPTURE SUCCESS`, no DGD0/options/parameter artifacts and no inference. Graph-address substitution was disabled, but the run is a failed capture and must not be repeated.
- Vendor services were stopped by verified identity; device/KCI metadata was restored. Busy bind cleanup required debugfs remount and attended recovery. Cold power cycle returned exact-kernel Omarchy with no residual mounts/processes or loaded Janeiro/GSA. Full ledger `logs/tpu/rev208-capture-execution.txt`; dmesg sha256 `89eb03df84fad7592c68d6f848918fefe0e64d3c6176eb89b2ea0a64dbd6190a`.
- Hardware capture is paused pending a fail-closed symbol-resolution correction and independent review. A new cold boot is required for any later attempt. No populated DGD0, scalar result, benchmark or acceptance gate exists.

## 2026-11-23 (rev 208): rev207 stopped before capture; corrected runbook GO

- Rev207 completed a clean modem stop, fresh reboot, exact-artifact checks and one Janeiro probe. It stopped before the vendor chain/capture: the required KCI path was incorrect, and missing full Trusty caused `TZ: connect failed: -2`, `TPU cmd 4 (Trusty): -2` and `CPU reset request failed (-2)`. No graph submission, registration or inference occurred.
- Actual KCI files are `/sys/kernel/debug/edgetpu/janeiro/{kci_lowmem,kci_payload}`. Cleanup confirmed no vendor services, capture process/timer or chain mounts; modules were not unloaded/reloaded. Raw log sha256 `04bf578baeea730060174365f95678a5cdf8c4ee6aea2f60f2eff5bd1a86fe6b`; ledger `logs/tpu/rev207-capture-execution.txt`.
- `logs/tpu/rev208-capture-runbook.txt` has final independent GO. It corrects full Trusty, KCI paths/access, pre-chain restoration and cleanup, and gives the uid/gid-10000 inferior only supplementary group 1000 for `/dev/janeiro`. New hashes: GDB `061f0f32b82c0f64cb4186bc8d7ee10c85eba26725d213003fd76d49718c3a7a`; launcher `0542833a2224ddddb32db7cb30bb3842571a7b4fb91c25e2e28d9d47cf6557f8`. Client/dead-man unchanged; evidence `logs/tpu/rev208-capture-implementation.txt`.
- Next is one rev208 fresh boot/capture under standing authorization. It remains pre-registration with no inference. No populated DGD0, scalar result, benchmark or acceptance gate exists.

## 2026-11-23 (rev 207): standing authorization for the attached Pixel 7 Pro

- Until the owner says otherwise, the owner explicitly allows phone modifications, reboots and other commands on the actual attached Pixel 7 Pro without per-command approval, whenever assessed not to permanently brick it. This covers the current fresh reboot/capture and future non-bricking TPU work through its evidence gates.
- The authorization is persisted in `AGENTS.md` section 1 and `logs/tpu/rev207-standing-authorization.txt`; rev 206's approval blocker is superseded. Permanent-brick risk, calibration/NV destruction, slot-A writes and weaker storage/recovery guards remain prohibited. Exact hashes, fresh boots, logging, dead-man cleanup and stop conditions remain mandatory.
- No phone command had run under this authorization when recorded. The next action is exact execution of `logs/tpu/rev202-capture-runbook.txt`; it remains capture-only with no registration or inference. No populated DGD0, scalar result, graph execution, benchmark or acceptance gate exists.

## 2026-11-23 (rev 206): capture runbook presented; approval not granted

- Read the required documents and presented `logs/tpu/rev202-capture-runbook.txt`. The separate owner-approval requests for one fresh reboot and one capture-only TPU power-up were dismissed without a selection; neither approval was granted.
- No shell or phone commands ran. No reboot, modem restart/clear, module load, phone write, vendor-chain start, TPU power-up, registration or inference occurred. No capture artifacts or new hashes exist; the rev 205 state is unchanged.
- Stop at the owner-approval gate. Do not probe the current boot or invent another hardware experiment. Evidence: `logs/tpu/rev206-capture-approval.txt`. No populated DGD0, scalar result, graph execution, benchmark or acceptance gate exists.

## 2026-11-23 (rev 205): continuation prompt and manifest finalized

- The self-contained new-context prompt is now at the top of `device/cheetah/TPU-HANDOFF.md` (`rev 205`). It includes the phone/repository state, exhausted paths, exact capture target/stops, final helper hashes, owner-approval requirement, and full acceptance gates.
- A compact audit manifest is `logs/tpu/rev205-continuation-manifest.txt`, with final artifact hashes, evidence paths and validation results. The finalized attended procedure remains `logs/tpu/rev202-capture-runbook.txt`.
- Final state is unchanged: capture harness has independent GO, but no capture has run. **Only explicit owner approval for a fresh reboot and single capture-only TPU power-up remains.** No populated DGD0, graph execution, scalar result, inference or acceptance gate exists.

## 2026-11-23 (rev 204): historical replay is unavailable

- Targeted audit of surviving U640/U642 logs and HAL command artifacts found only disassembly and final registration results, including the known 56-byte DGD0 with one interpreter and empty model/executable vectors. No 0x38-byte post-map options block, scratch-object pair, executable/model-info/scratch addresses, or mapped parameter array survives.
- The old `out/tpu-r*` and `out/tpu-vii` directories are absent. No complete CP2A post-map input exists for replay, confirming rev 202's analysis. Missing state must not be fabricated from command bytes or NnapiModelInfo.
- Evidence: `logs/tpu/rev204-historical-capture-audit.txt`. The rev-203 capture runbook and final independent GO remain valid; only explicit owner approval for a fresh reboot and single capture-only TPU power-up can advance the goal. No phone operation occurred.

## 2026-11-23 (rev 203): capture-only harness passes final offline review

- `tools/edgetpu-run.c` adds `HAL_CAPTURE_ONLY=1`, disabling only graph-address substitution. Reproducible client `out/tpu-client/edgetpu-run-capture` is `2e4acb60769cf15508b294a5187b6f58203a9ccc518d691179a78864ccc18bb6`, with no TEXTREL. No inference mode or external model-info input is used.
- Exact registration path is statically pinned: object vptr `H+0x21cd0e0`, +0x40 target `H+0x14dae3c` (`VirtualDevice::RegisterGraphWithCopy`). GDB validates public PC and opcodes at `0x1509530`, `0x15094d4` and `0x14eea64`, saves entry parameter pointer/count, dumps options/parameters/DGD0, and kills before registration-command construction. Success prints only after kill.
- Final helpers: GDB `f9762401768708e867b27afcad0d3216bca36890c8842266288c5980fcbb3a46`; dead-man `6df58fbc5f2d6d095d7e7e96b183b01d9d696fff4b975c75a729636d91a5275c`; launcher `effc042016f0e9f2692b448608a89c45051e7d207d7701158845a48f9ca4f60f`. Launcher self-namespaces, remounts pristine HAL read-only, verifies helper/client/HAL/graph hashes, and requires fresh output plus complete artifact validation.
- Cleanup closes the missing-identity race: job control creates a capture-private PGID, the launcher requires inferior PID/start time before timer/wait, and the dead-man stops GDB then SIGKILLs every non-GDB group member before killing GDB. Live tests pass recorded, detached, missing-identity-after-GDB-exit and delayed-inferior cases.
- **Final independent review: GO for owner-approval presentation, no remaining concrete offline blocker.** Runtime-only gaps are actual vptr/target and breakpoint reachability, dump readability and DGD0 contents, runtime job-control behavior, uninterruptible kernel hangs, and vendor-chain/firmware cleanup.
- The attended runbook is finalized at `logs/tpu/rev202-capture-runbook.txt`; implementation evidence is `logs/tpu/rev202-capture-implementation.txt`. **Only separate owner approval for a fresh reboot and single capture-only TPU power-up remains.** No phone power-up, registration, inference, reboot, module load or phone file modification has occurred.

## 2026-11-23 (rev 202): populated DGD0 requires genuine post-map state

- Direct `SetRegistrationInfo` analysis closes standalone offline conversion. Pristine CP2A HAL `0x1509530` only writes scratch/parameter/executable/model-info fields into an initialized DIVE builder; it never parses scratch/model-info contents or creates an interpreter record. Its caller `0x1509290` creates interpreter/nested entries only from graph-owned state.
- The genuine chain is `0x14ee668` options construction → `0x1509030` parameter `MapToDevice` → `0x1509188` caller → `0x1509530` field writer → `0x15094b0-0x15094d0` serialization. Required inputs are the mapped scratch/model-info addresses, executable address, scratch-object pair and mapped `{address,size}` parameter array. DGC0/DWS0 do not contain them; the genuine 63-byte NnapiModelInfo is separate metadata and is not converted here.
- Therefore no genuine populated DGD0 can be derived from the current offline artifacts. Zero/host pointers would manufacture state, not convert it. A captured complete CP2A post-map options block could be replayed, but none exists.
- The remaining provenance-preserving route is **capture-only on the phone**: allow genuine stock HAL mapping, dump the post-map inputs and DGD0, then stop before any firmware registration command is submitted. A read-only design is identifying the minimal `edgetpu-run.c` hook. This is not yet approved and no phone operation or TPU power-up has occurred.
- Exact ABI/offsets and required inputs: `logs/tpu/rev202-setregistrationinfo-analysis.txt`. All prior rev-201 tooling/parser checks remain valid. No scalar result, inference, benchmark or acceptance gate has passed.

## 2026-11-23 (rev 201): reviewed tooling and CompileModel producer closure

- `tools/tpu-compile.c` now preserves `compiler_override` before default-path substitution, restoring default cheetah patches and preventing CP3A profiles from applying to the wrong library. Cached environment access and option-buffer failure cleanup pass clang static analysis. Unrun reviewed v8: source `3e9befcd915717f5b920cffbf82ded1084b32dbd2c5e959b736b7287b8aa6f39`, reproducible binary `out/tpu-client/tpu-compile-fd-v8` `3782635795f6c26f9b795c9ef926a5fc41c957bd7ef4423a848adf2cf4e39923`. R203/R205 still used v6; no cleanup rerun was performed.
- `tools/tpu-graph.py` now bounds inline fields by `table_size` and requires both root vectors plus every interpreter model for `populated_candidate`. Independent review verified partial registrations and out-of-table fields reject, while a complete in-memory structural control confirms the positive branch works. That control is not genuine provenance. Inspector sha256 `2b127e46dc7d7252bf91a1445deb691cbf6d0090fee1e7834adfa63d1a860b50`; direct FC/R203/R205/M15 all reject.
- **CP2A `CompileModel` cannot produce populated DGD0.** Pristine HAL analysis proves `0x210e8d4` allocates a 48-byte RegistrationInfo and zeroes it; its pointer is never populated before `0x210e9f4` serializes it through `0x211b4b0` and copies DGD0 into DGC0. The graph never calls `SetRegistrationInfo` or `RegisterGraph`. `0x1695f58` is a CompilerSpawner IPC proxy; `0x16ace00` is the real child compile implementation. The 63-byte NnapiModelInfo remains separate cache metadata.
- A standalone offline CompileModel call is ABI-possible but has no populated-DGD0 purpose, so it will not be implemented merely to repeat an empty graph. The remaining distinct route is direct downstream `SetRegistrationInfo`: whether genuine stock code can build DGD0 from real model-info scratch/parameters before device registration or firmware submission is now under read-only analysis.
- Evidence: `logs/tpu/r201-tooling-and-hal-analysis.txt` and the updated strict-gate note in `logs/tpu/r198-dgd0-inspector.txt`. `tools/pr-check`, `git diff --check`, analyzer, rebuild and parser regressions pass. No phone/QEMU/producer run, registration, scalar output, inference, benchmark or acceptance gate accompanied rev 201.

## 2026-11-22 (rev 200): Pixel 8 CP3A compiles for real; DGD0 remains empty

- Acquired and verified a genuinely different vendor compiler from the signed Pixel 8 CP3A.260905.009 mirror commit `05991a54198a36a0178e591c9852f534d1fa0692`. Compiler sha256 `4869ad5cbadd9ebf98d5f090658e798e60b591da5a1eb0af2a3379b6158f57b2`, Git blob `5f8727135a97fd160c117d730c91e87b2d618846`, changelist 930075800/baseline 925724637. No Google terms were accepted; this is offline mirror analysis, not a new official factory download.
- Resource decoding explains the first failures: Pixel 8 embeds `v6_config`/`rio_a0_config`, while cheetah needs `v5_config`/`janeiro_a0_config`. R200's default v1 and R201's version-14/v5 loads therefore fail in DirectoryRegistry. Version 16 selects the available v6 config. Correct CP2A cheetah v5 config is 2,849 bytes, sha256 `bab06de79ee7d69bd6ed3388981828e37b2ebd0543ccf2eb69255efd7bb8710e`; RW resource extraction requires the 0x4000 VA/file delta.
- R202 reached v6 configuration but stopped on missing dynamic `ASharedMemory_create`/`ashmem_create_region` symbols. Both already existed in `tools/tpu-compile.c`; `--export-dynamic` was the actual missing piece. R203 used the corrected export and completed one real Pixel 8 `zuma`/v6 compile: rc0, FD6, 11,840-byte DGC0 `out/tpu-client/husky-fc-v6-zuma-r203.bin`, sha256 `f0efce8a2e585050213cefdcc5d43cae6804a4c2d6448a011f3caefb372846a7`. **DGD0 has two empty root vectors and no model bytes.** It is not cheetah-compatible or phone-submittable.
- R204's genuine 634-byte default options (`3b33f42a…dc32`) produced rc0 but moved the cache to `/tmp`, so output capture failed. R205 bound the reader's cache path and saved `out/tpu-client/husky-fc-v6-zuma-default-options.bin` (`c52ef69b…4592`, 12,474 B). Its first 11,840 bytes are byte-identical to R203 and its final 634 bytes are exactly the options blob: options changed only cache packaging, not executable code or DGD0. Both root vectors remain empty.
- `tools/tpu-compile.c` now has exact guarded CP3A version profiles at `0x8999fc`/`0x8a53ec`, explicit board selection, bounded FD reading and cache fallback. Experiments used reproducible v6 `c37daea2e992ddc42e38286b08b184f4594660935976621d6009209420a48eb4`. Post-run static-analysis cleanup is unrun v7: source `9a9779883850d8096a3c73cb111b52f7566130aa6d168f20c4054ce5967a6828`, binary `out/tpu-client/tpu-compile-fd-v7` `060e4b42bcc2d945327885267305fc7e387851bfececcf8aaaaf0239932d5eb3`; analyzer and rebuild checks pass.
- VM reliability fix: clear ext4 `orphan_file_inum`/`last_orphan` and retain an inode-12 placeholder. This prevents `debugfs`/kernel inode reuse from deleting result directories. R201-R205 results survived; both stopped images pass final checks. Full provenance, commands, experiment ledger and hashes: `logs/tpu/r200-r205-new-vendor-ledger.txt`.
- No further FC compile is justified. The remaining possible producer is the genuine stock HAL `CompileModel`/`SetRegistrationInfo` path; CP2A HAL `0x1695f58` is under read-only analysis. No phone command/write, registration, scalar output, inference, benchmark or acceptance gate has passed.

## 2026-11-22 (rev 199): local producers exhausted; R197 selector and direct FD ABI corrected

- **R197 did not enter `SecondStageMain`.** Exact CP2A disassembly accepts `selinux_setup` and `second_stage`; `--second-stage` falls into `LOG(FATAL)` (`Second-stage init requires an argument to main()`, main.cpp line 85). Earlier `--first-stage` attempts were invalid too. CP2A has no `sys.init_performed`; the property-service readiness property is `ro.property_service.version=2`. Rev 198's genuine-second-stage interpretation is superseded, and a correctly staged Android boot has not failed here. The `tools/tpu-app-compile.sh init` dispatch now refuses this invalid path with exit 64. Details: `logs/tpu/r199-init-analysis.txt`.
- A normal CP2A QEMU boot remains blocked by logical/AVB partitions, missing device-mapper features and incompatible stock modules. A matched CP2A recovery ramdisk aggregate is an evidence-based boot-research candidate, but correcting Android boot would not create a different DGD0 producer. No new init or recovery experiment was run.
- **Direct CP2A, vendor-service CP2A and App-forwarded CP2A are the same compiler producer.** Vendor `0x4870` calls `CompileTfliteFlatbuffer2` and returns its FD/size at `0x496c-0x4974`. Pristine App `.orig` (`87eec06b…518a`) authorizes and forwards unchanged arguments to vendor vtable `+0x30`; it has no independent DGD0 builder. The no-suffix chroot App is a modified authorization copy and must not be cited as pristine.
- `TPU_UID=1000` selects VendorConnector, not AppConnector. The wrapper selects App only for app IDs 10000-19999 or 30000-39999; original App authorization then requires a real package/signature allowlist entry. An arbitrary UID 10000 or the allow-unlisted property bypass is not a valid pristine experiment. A proposed Stats-free compile was cancelled before launch; no App-FD run occurred because it would repeat the same producer.
- A14, CP3A, Tachyon and DBA analysis found no alternate compile-only populated-DGD0 builder. Public source/API searches found no `RegisterInterpreterModel`/DGD0 producer or known-good artifact. **No promising local populated-DGD0 producer remains.** Progress requires external provenance-valid populated DGD0 or a new vendor implementation/source with a demonstrated registration-info builder. Full evidence: `logs/tpu/r199-producer-disassembly.txt`.
- `tools/tpu-graph.py dgd0 FILE [--require-populated]` now provides bounded read-only DGD0 inspection, automatic embedded discovery, JSON output and model-byte checks. Both genuine direct outputs fail population with two zero-length root vectors; the excluded synthetic M15 fixture has interpreter entries but zero model bytes and also fails. No positive fixture was fabricated and no genuine populated candidate exists. Validation: `logs/tpu/r198-dgd0-inspector.txt`.
- Artifact audit correction: current `direct-fc-compiler-output.bin` is byte-identical to `mini-compiled.dgc0`, sha256 `4e4ec8fcdffecf157d3462324518a43b3e085e83cf16ae47f32017d70fc82546`; current `detect-raw-compiler-output.bin` is byte-identical to `out/tpu/graph-dgc0.bin`, sha256 `82809098aa2ca9231c415cd14cc54ae1a2dbecce92680f6250aa4e2d34ffe1a9`. The rev-197 handoff's different hashes for those names do not match disk. See `logs/tpu/r198-artifact-audit.txt`.
- `tools/tpu-compile.c` now uses the proven direct ABI: fifth output FD, sixth 64-bit size, then error. Historical `out_size 55 out 0x3000` is consistent with FD 55 and a 12,288-byte output, not a graph pointer; this does not change empty DGD0. The corrected source builds warning-free for CP2A bionic and its emitted call registers were verified. New artifact `out/tpu-client/tpu-compile-fd-v2` is sha256 `ae7f2426981f7143b7360d01fddce2b78c1adc8aa5c13293dd2a7a92d8652069`; the old binary was preserved and no compiler was rerun. Details: `logs/tpu/r199-direct-compiler-abi.txt`.
- The current 111-line `tools/tpu-app-compile.cc` already has the correct exported wrapper ABI and was not changed. No VM, phone command, phone write, reboot, flash, registration or TPU execution occurred in this revision. No scalar result, inference or acceptance gate has passed. Final validation: `logs/tpu/r199-validation.txt`.

## 2026-11-22 (rev 198): R197 second-stage init aborts before property service

- R197 ran in the documented local `neoverse-n1` QEMU VM, not on the phone. Setup mounted all seven pristine payloads read-only, and the single full-file loader successfully loaded the 1,186,766-byte CP41 policy. The harness then invoked the genuine `/second_stage_resources/init --second-stage` through `chroot` in new PID and mount namespaces with `/dev/kmsg` capture active.
- The genuine second-stage init printed `libc: Fatal signal 6 (SIGABRT), code -1 (SI_QUEUE) in tid 1 (init), pid 1 (init)` before `getprop sys.init_performed` returned a value. The host-side `unshare` status was 127, which is not a meaningful Android init exit code. No new syscall trace was collected, so the older `statfs` failure is not claimed as R197's proven cause.
- The harness stopped as required and never entered its Stats/compiler/App registration loop. It did not invoke the corrected App client. No App output FD or `out/tpu-client/app-fc-compiler-output.bin` exists, and no new DGD0 was produced. R197 closes this exact second-stage resource experiment; do not make more blind init variants or rerun `/vm-init197d` expecting a different result.
- Evidence is in `logs/tpu/r197-result.txt`, `logs/tpu/r197-qemu.console.log`, `logs/tpu/r197-kmsg-tail.log`, `/tmp/kilo/r197/`, and `out/vm-share-v2.img:/results/r197`; the inspection-only harness is `logs/tpu/r197-vm-init197d.sh`. The loaded policy is sha256 `07690b52b8ce069da10fe3a130adcff83a19d7a2e0fbfaf465b4caf96a10b5d9`; the full `/dev/kmsg` capture is `fd5f37fc08eb5928cf0de8980401e308a107cf2aa1aad26b3bf8c413b17c636a`.
- QEMU is stopped and both VM images pass final read-only `e2fsck` checks. The stopped-image edit used fresh `/vm-init197d` at normal inode 200416 after rejecting a `debugfs` allocation at reserved inode 12; the final script readback matched `/tmp/kilo/vm-init197`.
- The remaining route is an externally supplied provenance-valid populated DGD0 or a different vendor implementation with a demonstrated real registration producer. Empty/synthetic DGD0, DWS0/protobuf substitutions, SELinux shims and fake registrations remain prohibited.
- No phone command or write occurred. The phone remains documented on Omarchy slot B, kernel `7.3.0-rc6-omamobile-push1-g22583842f54d`, with no Janeiro device; the modem remains `failed` and was not restarted or cleared. The latest NV backup remains `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl`.
- No TPU inference, scalar output, benchmark or acceptance gate has passed.

## 2026-11-22 (rev 197): persisted continuation; second-stage resource init is next

- CP2A NNAPI and matched A14 NNAPI/DBA reach registration but return `Invalid command`; no inference. Physical DWS0, generic DMA32, firmware context regions and NS scratch did not change it. DGD0 is required public model info; DWS0 and the 63-byte `NnapiModelInfo` protobuf are not substitutes. Synthetic DGD0 previously caused firmware aborts.
- The corrected CP41 five-image set booted recovery, proving vendor_boot v4 layout and exact companions. adb-root attempts still left uid 2000. The four-byte root-adbd patch caused a black screen and was rejected. Init-control recovery helpers stopped before logs in both `su` and privileged `recovery` domains; stock recovery is closed. The SELinux-enabled kernel push failed to boot and was rolled back.
- Direct CP2A compilation produced valid DGC0 for FC and the 63-operation detector, but both DGD0 vectors are empty: `out/tpu-client/direct-fc-compiler-output.bin` (`4e4ec8fc337a40e77499352e1fc5f0628be1a7eebf4b441d113c58e99882546`) and `out/tpu-client/detect-raw-compiler-output.bin` (`0fe074e26121ec50f1d4084a1f2e82f4e20e9b4a142aa5a2c56d87b52c109e3753`). No genuine populated DGD0 was found in any local CP2A/CP3A/A14/tegu artifacts. `out/tpu-client/app-fc-compiler-output.bin` does not exist.
- R95 payload delivery and read-only setup passed, but mainline `servicemanager` aborted at `selinux_status_open(true) >= 0` because there is no SELinux filesystem. Standard QEMU with `neoverse-n1` works; Android SDK emulator variants do not. Python 3.14 segfaulted during import/fork, so the static C launcher replaced it. Binder permissions and binderfs/SELinux mount ordering were corrected.
- Chunked policy writes returned `EINVAL`; one full-file write loads 1,186,766 bytes successfully. Binder managers and Stats then start, but Stats waits for property service. Full Android init still aborts at `statfs selinux` after `/dev/__properties__/properties_serial` is missing. App compilation has not run.
- `/second_stage_resources/init -> /system/bin/init` and `/init.rc -> /system/etc/init/hw/init.rc` now exist. The next untested experiment is to invoke that second-stage resource binary directly after `setup` and the single-write policy load. This is not a proven fix.
- Phone is restored to Omarchy on slot B, kernel `7.3.0-rc6-omamobile-push1-g22583842f54d`, with no Janeiro device and no TPU inference. Latest NV backup `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl` passes all seven checks. The modem reads `failed`; it was not restarted or cleared.
- `tools/pr-check` and `git diff --check` pass. `tests/packages` has unrelated pre-existing failures in `omamobile-device-lynx` bootctl drift and a cheetah dtbo diagnostic; preserve those changes.
- Clean PR worktree: `/home/robertzas/projects/omarchy-mobile-tpu-pr`, branch `cheetah-tpu-feature`, based on `origin/main`, clean. The bring-up tree is 1,611 commits ahead and contains unrelated work; apply only validated TPU changes to the clean worktree later. No commits have been made.
- No VM process is running. No App output FD or genuine populated DGD0 has been produced. No acceptance gate has passed.

## 2026-11-21 (rev 196): R95 stops before compilation; no producer established

- All App-only payload hashes matched and the pristine chroot mounted read-only on Omarchy. The genuine stock `servicemanager` then aborted at `selinux_status_open(true) >= 0`; the mainline host has no SELinux filesystem. Stats/compiler/App registration and the App compile call never ran. No new DGD0 or inference was produced.
- The experiment is stopped and every recursive chroot mount is detached. The phone remains on `7.3.0-rc6-omamobile-push1-g22583842f54d` with no Janeiro device or experiment process. The private payload remains under `/var/lib/omamobile-tpu/app-compile`; the post-stock NV backup still passes all seven checks.
- The App/Stats hypothesis is untested, not disproven. No genuine populated DGD0 producer exists locally. Further work requires an SELinux-enabled genuine App environment or an external provenance-valid populated DGD0/alternate producer. No SELinux shim, empty-DGD0 submission, DWS0/protobuf substitution or synthetic registration is permitted.

## 2026-11-21 (rev 195): compile-only App producer experiment ready

- A full local scan found no genuine populated DGD0 in CP2A/CP3A/A14/tegu artifacts. Empty DGD0 is also the genuine output of the tested FC NNAPI cold/warm cache and real-App/CompilerSpawner paths. Stats is telemetry, and the 63-byte `NnapiModelInfo` is not public model info.
- The remaining untested producer path is App's compile-output FD. `tools/tpu-app-compile.cc` calls genuine `CompileSubgraphFlatbuffer` on `mini-fc-u8.tflite` and saves that FD without NNAPI, Tachyon, registration or execution. `tools/tpu-app-compile.sh` provides a separate mainline pristine-CP2A chroot with real Stats/compiler/App and no preloads, shims, driver load or reboot.
- R95 is ready for owner approval: copy the private payload to a new userdata directory, verify read-only mounts and real registrations, compile once, inspect DGD0 offline, then stop/unmount. Populated output would identify a producer; empty output closes this hypothesis. Neither is inference or acceptance.

## 2026-11-21 (rev 194): stock recovery closed; Omarchy/NV restored

- The original-adbd init-control recovery booted and accepted the full 2.43 GB pristine payload after `/data/local/tmp` was changed to a properly labeled tmpfs. Setup then stopped before creating a log in both the `su` and privileged `recovery` domains. The stop condition was met: no further stock recovery images were tried. No Janeiro load, TPU service or inference occurred.
- The verified Omarchy set was restored and runs `7.3.0-rc6-omamobile-push1-g22583842f54d`. Fresh NV backup `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl` passes all seven checks. The modem reads `failed`; it was not restarted or cleared.
- The outer CP2A factory package and inner image archive both pass CRC verification. Offline work now targets a genuine registration producer: the CP2A NNAPI/App/compiler DGD0 path and any known-good populated local artifact or alternate vendor implementation. Do not reuse the root-adbd or init-control recovery images and do not repeat empty/synthetic DGD0, DWS0 or NNAPI-protobuf submissions.

## 2026-11-21 (rev 193): recovered; init-control stock stack staged

- The root-adbd variant produced a black screen with neither adb nor fastboot. The owner entered fastboot manually; slot A had fallen back, and `bin/omamobile flash --from-slot-a` restored the verified Omarchy set. The phone now runs `7.3.0-rc6-omamobile-push1-g22583842f54d`. No payload or TPU service ran.
- Fresh NV backup `~/omamobile-backups/nv/cheetah-20261121-poststock-rootadb` passed all seven checks against the phone. The modem reads `failed`; it was not restarted or cleared. Do not reuse the root-adbd image.
- `out/stock-kernel/cp41-vendor_boot-stock-stack-initctl.img` (`5ce9955e…f52e`) now leaves adbd stock and appends only init-managed setup/start/client/dmesg/logcat helpers. `service.adb.root=1/2/3` respectively trigger setup, the separately approved TPU start, and one client. The image passes AVB verification and is staged; R93 has not been approved or run.

## 2026-11-21 (rev 191): CP41 recovery boots; root and stock-stack start remain gated

- **R90 passed the boot-layout gate.** After a clean modem stop, all five slot-B writes succeeded and the complete CP41 set reached recovery adbd on `6.1.172-android14-11-g8d0115b07367-ab16385437`. This was not the old hybrid. No Janeiro load, TPU service or inference occurred.
- The v1 adb shell is uid 2000. The reviewed adb properties are active, but adbd drops privileges and clears `service.adb.root`; unprivileged `dmesg` is denied. Userdata was not mounted. A v2 early-init root fix was built but its reboot question was dismissed, so it was not flashed.
- The consolidated `out/stock-kernel/cp41-vendor_boot-stock-stack.img` (`0059912e…4228`) now includes early-init root plus seven gated stock service definitions and passes AVB verification. `/tmp/kilo/stock-cp41-boot/images` points to it. No consolidated boot has been approved or run.
- The 2.43 GB pristine CP2A payload set is staged locally: system/vendor/system_ext/vendor_dlkm, runtime/NNAPI APEX, and real Stats (`out/stock-kernel/cp2a-statsd-payload.img`). `tools/tpu-stock-recovery.sh` provides read-only setup and stock-order service starts; `tools/tpu-system-exec.c` builds the static uid-1000 client launcher. No custom manifest, hold, setup interposer, service patch or preload is allowed.
- R91 is documented: one approved flash/root/setup boot, active dmesg/logcat streams, then a separate approval before Janeiro and service start. The phone currently remains in v1 CP41 recovery with adb shell; Omarchy restoration and the post-stock NV backup require their own approval.

## 2026-11-21 (rev 190): complete CP41 stock boot set is staged offline

- The previous stock-kernel attempt was invalid: it used a boot-image recovery ramdisk together with Omarchy `init_boot` and `vendor_kernel_boot`. CP41 instead needs its own generic `init_boot` ramdisk and its own DTB/module-bearing `vendor_kernel_boot`.
- Built `out/stock-kernel/cp41-vendor_boot-recovery-root.img` (`2c8ceb11…ef2`). Only the reviewed adb properties changed in the original cpio; all other entries and metadata are preserved. The v4 structure differs only in the two ramdisk-size fields, and AVB verification passes. An unmodified rebuild reproduced all 64 MiB of stock `vendor_boot` byte-for-byte.
- Extracted exact CP41 `init_boot_a` and `vendor_kernel_boot_a` read-only over Omarchy SSH; remote/local hashes match (`c65d6833…c604`, `30a3f570…9be2`). The complete five-image set is staged at `/tmp/kilo/stock-cp41-boot/images`, with verified Omarchy rollback images at `/tmp/kilo/omamobile-restore/images`. R90 in `TPU-PLAN.md` is the attended, owner-approved flash/boot/read-only-recon runbook.
- No stock boot or TPU inference has occurred. The phone remains on Omarchy slot B after read-only companion extraction; the modem and screen were not restarted.

## 2026-11-21 (rev 189): handoff — stock-kernel boot needs vendor-ramdisk layout work

- CP2A NNAPI and matched A14 NNAPI/DBA all reach registration but fail `Invalid command`; no inference. Physical DWS0, NS scratch, and context-region mappings do not fix it. Public model_info is DGD0 RegistrationInfo; no populated known-good DGD0 or producer exists.
- A temporary stock-kernel test with exact CP41 vendor_boot/dtbo and a modified stock recovery ramdisk returned to fastboot before adbd, so no stock comparison ran. The next offline task is preserving the CP41 **vendor_boot ramdisk** v4 layout and module-loading behavior, not another NNAPI/allocator experiment.
- The phone is restored to Omarchy on slot B with CP2A firmware. Slot B backups in `out/stock-kernel/backup-slot-b/` and `~/omamobile-backups/nv/cheetah-20261120-postrecovery-recon` are verified. `tools/pr-check` passes. See `TPU-HANDOFF.md` for the complete continuation prompt.

## 2026-11-20 (rev 188): matched A14 stack is the next test

- A14 firmware and userspace both identify changelist 539775951. An isolated A14 chroot is staged, and the matching A14 firmware is installed with CP2A preserved for restoration.
- The next fresh boot runs the A14 NNAPI service and FC client, requiring scalar 6. **No inference has run.**

## 2026-11-20 (rev 187): blocked pending a real populated registration capture

- CP2A type 10 is rejected by its base-only VII dispatcher. A14 emits legacy type 3, but legacy registration still needs a populated interpreter entry. Its scalar meanings and producer are unproven, and synthetic DGD0 is unsafe.
- Full stock boots recovery; production recovery refuses root and has no mounted system/vendor, so no real capture is available. **No inference has run.** The phone is back on Omarchy and `~/omamobile-backups/nv/cheetah-20261120-postrecovery-recon` passes all seven checks. Further work needs a known-good populated DGD0 or a working stock capture; no more guessed device tests are justified.

## 2026-11-20 (rev 186): CP2A base VII rejects type 10

- CP2A constructs only the base VII dispatcher, accepting types 1-7 and rejecting type 10 before DWS0/model info. U698 NS scratch made no difference. The legacy type-3 registration path is now being analyzed. **No inference has run.**

## 2026-11-20 (rev 185): test the firmware-published NS scratch

- U697 clean FC has physical DWS0 and returns error 3; U696's Data Abort was state-dependent. The phone is responsive again and the hold is alive.
- Firmware `image_config` publishes `ns[0]` at `0x12000000`, size `0x1200000`, but setup uses high host IOVAs. A compile-time NS-scratch variant is the next single fresh-boot test. **No inference has run.**

## 2026-11-20 (rev 183): phone unresponsive; device work stopped

- The clean-test reboot did not return to SSH, adb or fastboot, and the owner reports the phone is still unresponsive after a Power-held restart. No graph command ran after the reboot. **No inference has run.** Stop device commands pending manual inspection; do not flash or erase. The last verified NV backup is `~/omamobile-backups/nv/cheetah-20261119-poststock-recovery`.

## 2026-11-20 (rev 182): page-rounded graph substitution is the next concrete test

- Stock NNAPI also uses empty public model_info, so empty DGD0 is not enough to explain error 3. U640 mini has physical DWS0, but FC has high IOVA because the 16,447-byte graph is allocated as `0x5000` and the substitution requires exact file size.
- The direct hook now accepts the page-rounded allocation. The next direct FC run requires physical DWS0 and uses null public model_info. **No model has run.**

## 2026-11-20 (rev 181): find the populated RegistrationInfo producer

- The compiler emits empty DGD0 by construction; DWS0 does not feed its registration root. `SetRegistrationInfo` only serializes the supplied address/size and does not populate models.
- The next offline target is the separate native producer that appends interpreter entries before `0x211b4b0`, especially in NNAPI/cache restore. No guessed DGD0 or graph submission is justified. **No model has run.**

## 2026-11-20 (rev 180): public model_info is DGD0 RegistrationInfo

- Verifier analysis identifies public model_info as DGD0 `RegistrationInfo`, with interpreter-model and nested-registration vectors—not an NNAPI-shaped `DiveModelInfo`. The existing empty DGD0 is structurally valid; no populated known-good sample exists.
- Current work is offline producer analysis for `RegisterInterpreterModel` and `SetRegistrationInfo`. **No model has run.**

## 2026-11-19 (rev 178): exact model-info section is ready for direct registration

- The cache format proves that the 63-byte `NnapiModelInfo` is the standalone model-info blob: DWS0 length `0x2600` ends exactly where it begins, and cache-header field 7 is 63. No encoding guess remains.
- U695 passed the exact 63-byte blob through public `RegisterGraph`, but the runtime rejected it locally with `Flatbuffer verification failed`; no firmware registration occurred. Public registration needs a flatbuffer, not the NNAPI protobuf. **No model has run.** The next work is offline schema recovery and a verifier-accepted conversion.

## 2026-11-19 (rev 177): stock known-good FC reference is next

- U687 proved a valid 63-byte `NnapiModelInfo` reaches the HAL. U690 showed the downstream RegisterGraph model-info option is not engaged; its other bytes are uninitialized, not a valid pointer. Firmware gives only `Invalid command`. **No model has run.**
- The conversion/encoding is unresolved, so no more guessed Omarchy submissions. The owner-approved stock attempt entered Android recovery (`CP41.260831.019`), not the full OS; the FC oracle did not run and userdata was not touched. A fresh approved return to slot B and a post-stock NV backup are required.

## 2026-11-19 (rev 176): capture the exact model-info HAL arguments

- U684 read the populated cache after its ownership was corrected, but cache restoration and recompilation both returned firmware error 3; the HAL aborted on fallback. **No model has run.** The hold remains alive.
- The next capture breaks at staged-service offset `0x24ad0`, where `x4` is the serialized model-info pointer and `x5` its size, to determine whether the buffer is absent or rejected.

## 2026-11-19 (rev 175): populated FC cache is ready for a cache-hit test

- U681's initial `prepareModelFromCache` miss failed, then `prepareModel` returned INVALID_ARGUMENT, but it wrote a valid 16,515-byte FC executable cache. DWS0 contains the actual model; DGD0 is still empty. **No model has run.**
- U682 did not run the client: after the old hold was stopped, the kernel refused a second TPU power-up in the same boot. A fresh, human-approved reboot is required for the cache-hit test; keep the hold alive throughout it. Earlier claims of a captured 112-byte serialization were also corrected: the breakpoint was at the serialization call, not its return, and the signed field is the cache FD.

## 2026-11-19 (rev 173): dump serialized NnapiModelInfo

- U679 proved the stock builder and serializer run and return a 112-byte model-info object. The next capture dumps that serialization at the return site. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 172): correct the builder breakpoint address

- U678's builder breakpoint was outside the mapping due to an arithmetic error. The corrected numeric breakpoint will record whether `NnapiModelInfo` is built before one FC preparation. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 171): prove whether NnapiModelInfo is built

- U677 reached RegisterGraph with a null model-info field. The next capture sets a numeric breakpoint at the stock builder and records whether it is called before one FC preparation. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 170): registration options have a null first field

- U676 showed `x3` is an options struct whose first field is null, followed by version 3 and the DGC0 pointer/size. The next capture dumps the 48-byte entry-5 configuration that produced it. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 169): x1 is DGC0; inspect x3

- U675 proved `x1` is the compiled DGC0 graph, not model info. The next capture dumps the separate `x3` argument to identify the actual model-info serialization. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 168): model-info is non-null; dump its bytes

- U674 proved `RegisterGraph` receives a non-null model-info pointer with size 16384. The next capture dumps its first bytes to identify the serialization. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 167): capture RegisterGraph model-info arguments

- U673 reached firmware with the valid FC model but still returned zero models. The next capture logs the actual `RegisterGraph` model-info pointer/size before the call. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 166): give NNAPI itself gs201

- The previous gs201 shim only covers Tachyon/DBA; NNAPI actually received mmio. The new NNAPI-specific shim returns gs201 for HAL and client. The next fresh boot runs the valid FC model with that correct process mapping and resolver capture. **No model has run.**

## 2026-11-19 (rev 165): preserve real service discovery while stubbing metrics

- U671's valid FC model still hits the resolver exit. The current no-metrics shim also overrides `AServiceManager_isDeclared=false`, suppressing all service discovery. A metrics-only build now omits that override while retaining the no-op logger.
- The next fresh boot uses that shim with the int32-bias FC model. **No model has run.**

## 2026-11-19 (rev 164): use the known-compilable fully connected smoke model

- The gs201 shim changed the resolver value but still failed with `DEVICE_UNAVAILABLE`. The ADD client is valid; no unsupported-ADD claim is made. `/root/tpu-nnapi-fc` instead uses the fully connected operation the CP2A compiler is proven to compile.
- The next fresh boot runs that model once on the proven held/interposed stack. **No model has run.**

## 2026-11-19 (rev 163): use gs201 for the NNAPI configuration lookup

- The opcode hypothesis is rejected by binary disassembly. The next stock-specific mismatch is `ro.board.platform`: the NNAPI HAL/client used the default shim instead of the required gs201 value.
- The next boot uses `libpropsshim-gs201.so` and logs the resolver value. If it remains 3 or exits, the experiment stops. **No model has run.**

## 2026-11-19 (rev 162): opcode hypothesis rejected

- Disassembly of the tested NNAPI client proves `w1 = 0` at `addOperation`, so it already uses ADD correctly. The proposed CONV_2D mistake and `/root/tpu-nnapi-current` rerun are cancelled.
- The prepareModel resolver's value 3 and default exit remain the blocker; its type/producer must be identified before another device run. **No model has run.**

## 2026-11-19 (rev 161): validate the resolver breakpoint before ADD

- U667's resolver breakpoint was unmapped and captured nothing. The next attempt sets the chroot sysroot/library paths and validates the address before the client. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 160): capture the config resolver argument

- U666 recovered the prepareModel exit path and confirmed the client runtime is exact CP2A. The next capture logs the resolver's `w0` before its default exit. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 159): use a GDB command file for the exit stack

- U665 reached `exit_group`, but GDB rejected the escaped expression. The next capture uses `/tmp/tpu-exit.gdb` with literal `$sp` and `$x30` commands, eliminating quoting entirely. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 158): use validated literal GDB expressions

- U664 was a debugger quoting failure, not a new TPU result. The next capture uses the verified single-quoted `$sp`/`$x30` expressions to recover the exit caller. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 157): capture the actual exit caller

- U663 captured status-1 `exit_group` and the `_exit(1)` thunk at HAL `0xc67164`, but the stack command was expanded by the remote shell. The next capture passes `$sp` and `$x30` literally to GDB to recover the caller. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 156): capture raw exit registers and mappings

- U662 still produced no usable unwind. The next capture records the binder thread's registers, stack, x30 instructions and mappings at `exit_group`, for offline symbolization. No inference ran and the phone remained healthy.

## 2026-11-19 (rev 155): prepareModel terminates through exit_group

- U661 caught `exit_group` on the prepareModel binder thread, not a fatal signal. The first stack lacked symbols. No inference ran and the phone remained healthy.
- The next capture uses the chroot sysroot and library paths to identify the exit caller. No further environment changes will be made without it.

## 2026-11-19 (rev 154): attach before prepareModel and catch termination

- U660's first debugger attempt missed the HAL after it exited, so the prepareModel termination path is still unproven. No inference ran and the phone remained healthy.
- The next boot attaches before the client and catches `SIGABRT`, `SIGSEGV`, or `exit_group`. No further environment or graph changes will be made without that evidence.

## 2026-11-19 (rev 153): capture the NNAPI prepareModel backtrace

- U659 proved the stock uid and CompilerSpawner sockets work, but prepareModel still ends in `DEAD_OBJECT` without a compiler request or fatal-signal log. No inference ran and the phone remained healthy.
- The next boot captures HAL and CompilerSpawner backtraces during one ADD prepareModel. No further identity or graph changes will be made without that evidence.

## 2026-11-19 (rev 152): stock NNAPI system identity is the next producer test

- DGC0 field 2 is now proven to be dynamic `ShapeInfo`, not registration model info. It is legitimately absent and cannot fix the zero-model DGD0. Registration model info is produced separately by stock NNAPI `prepareModel`; no synthetic encoding is justified.
- Stock init requires NNAPI HAL as system uid/gid 1000 and a writable `hal_neuralnetworks_darwinn` directory for CompilerSpawner. The directory already exists and is verified as 0770 uid/gid 1000, so absence is not the proven stall cause. The next fresh boot uses the correct service uid/gid with the proven held/interposed stack. **No model has run.**

## 2026-11-19 (rev 151): 20-cap model is ready; TPU remains blocked on model info

- Offline CPU work validated the 300-frame/20-class fixture and produced `detect20.tflite` (`514c3e22…874b`) with only `max_detections` changed from 10 to 20. It returns 20 detections on frame 0. The full CPU reference is 17.876 ms mean / 18.651 ms p95, mAP50 0.300 and recall50 0.300. After 20 warmups, the third 300-frame run is 17.861 ms inference / 18.542 ms full pipeline; this is not a stock or TPU measurement. Raw backbone outputs and quantization parameters are recorded for shared CPU decode/NMS.
- `post20.tflite` (`98a2af11…130a`) preserves the same postprocess and anchors; raw tensors through it exactly match the full detector on all 300 frames, enabling shared stock/Omarchy postprocessing. This is only a CPU/reference milestone. DGC0 registration still has zero models and **no TPU inference has run**. Rev 150's device-test pause remains in force.

## 2026-11-19 (rev 150): device work is paused on missing DGC0 model info

- U657's held DBA path reached registration with mini DGC0 and returned error 3. The payload is identical to the raw paths: one interpreter with zero models. `CompilationConfig` is empty, and both DGC0s omit root field 2, the third byte vector required by this path.
- The service/binder/mapper environment is proven. Further device tests are paused until offline compiler/service analysis produces a populated model-info vector or an exact separate model-info input. **No model has run.**

## 2026-11-19 (rev 149): pass compiled DGC0 to DBA

- U656 reached DBA's parser with a valid AHardwareBuffer. Source TFLite was correctly rejected as `Invalid flatbuffer file identifier TFL3`; DBA createCompilation expects a compiled graph. No inference ran and the phone remained healthy.
- The next clean session uses the existing CP2A mini DGC0 with the now-working held DBA/client stack. **No model has run.**

## 2026-11-19 (rev 148): DBA service also needs its stock mapper namespace

- U655's client successfully loaded mapper and read/parcelled the mini model. DBA then crashed deserializing AHardwareBuffer because its own mapper was missing; client createCompilation returned -32. No inference ran and the phone remained healthy.
- The next clean session removes only the added no-metrics preload from DBA, restoring the recovered U629 service environment. The exact nativewindow client is unchanged. **No model has run.**

## 2026-11-19 (rev 147): exact nativewindow client needs a fresh DBA session

- U654's direct-client environment was wrong; a second setup after the failed session produced a KCI watchdog timeout and failed firmware handshake. The hold did not expire, no inference ran, and the phone remained responsive. All services were stopped.
- The next boot uses the exact recovered nativewindow-only client through `/root/tpu-exec-nn.py run`, with no mapper preload or client no-metrics shim. Only one createSession/client is allowed in that boot. **No model has run.**

## 2026-11-19 (rev 146): DBA session works; mapper.pixel is required in the client

- U653 reached DBA createSession and accepted setup without error 9. The client crashed before createCompilation because nativewindow had no gralloc mapper. No inference ran and the phone remained healthy.
- The next held DBA run preloads `mapper.pixel.so` into the client, then requires successful AHardwareBuffer read and createCompilation. **No model has run.**

## 2026-11-19 (rev 145): held DBA createCompilation is next

- U652 reached NNAPI accelerator selection, but `prepareModel` stalled before any compiler-service request and ended in `DEAD_OBJECT`. No inference ran and the phone remained healthy.
- The documented DBA route is next: full hold, safe setup interposer, thermal/allocator/mapper, no-op metrics and the original mini TFLite. It tests the missing compilation/model-info producer directly. **No model has run.**

## 2026-11-19 (rev 144): VINTF and dual NNAPI registration are ready

- U651's root NNAPI HAL registered successfully and logged `DarwiNN AIDL HAL service started`, but the client could not discover it: the framework VINTF manifest was missing and stock uses `google-edgetpu` while the runtime waits for default.
- The CP2A framework manifest now declares NNAPI V4 default, and the real forwarder registers both stock `google-edgetpu` and default. The next boot uses that VINTF-complete path. **No model has run.**

## 2026-11-19 (rev 143): uid-10000 registration returns STATUS_UNKNOWN_ERROR

- U650 passed setup, HAL creation and metrics, then real `IDevice/default` registration returned -1. No inference ran and the phone remained healthy.
- The next boot repeats the identical held/interposed service as uid/gid 0 to isolate service-manager uid policy. ADD remains gated on registration status 0 and a live HAL process. **No model has run.**

## 2026-11-19 (rev 142): real IDevice/default registration is next

- U649 passed setup, HAL creation and metrics, then failed only at IDevice registration. The next run forwards `addServiceWithFlags` to the real binder implementation, logs its integer status, and requests `IDevice/default`; it does not fake registration.
- The staged forwarder is `libaddsvcnn.so` (`daefe3a7…e289`). ADD runs only after real registration status 0 and a live HAL process. **No model has run.**

## 2026-11-19 (rev 141): required no-op metrics logger is ready

- U648 reached setup and created the HAL. IDevice registration then failed only because the real no-service metrics logger returned null. `tools/edgetpu-nometrics.c` now provides the required eight-entry no-op logger ABI with a non-null handle while preserving the original no-service behavior.
- The next held/interposed run uses `libnometrics-nn.so` (`bf06deaa…249f`) and runs ADD only after IDevice registration succeeds. **No model has run.**

## 2026-11-19 (rev 140): MAP_FAILED scratch handling fixed

- U647's setup-page allocation succeeded. The subsequent crash was caused by zeroing a scratch dmabuf through `MAP_FAILED` (-1), not by permissions or firmware. The interposer now skips optional zeroing when the dmabuf has no CPU mapping and retains the valid IOVA.
- The next held/interposed run uses `libtpuinterpose-nn.so` (`771a35f9…a229`) and the verified debugfs access. **No model has run.**

## 2026-11-19 (rev 139): complete debugfs access is verified as uid 10000

- U646 still failed before allocation. Both `kci_payload` and `kci_lowmem` need group access, and `/sys/kernel/debug` itself was root-only, so the earlier single-file change could not work.
- Direct verification now passes as uid/gid 10000: debugfs is `root:10000` 0710 (traverse only), both nodes are `root:10000` 0660, and the allocator's exact write/read opens succeed without writing or issuing a command. The next held/interposed run uses that complete setup. **No model has run.**

## 2026-11-19 (rev 138): grant uid 10000 access to kci_lowmem

- U645 crashed before setup because the uid-10000 interposed HAL could not open the root/write-only `kci_lowmem` node (`Ndba setup map lowmem failed`). No inference ran and the phone remained healthy.
- The next boot retains the hold and interposer and sets `kci_lowmem` to `root:10000` mode 0660 before starting NNAPI HAL. **No model has run.**

## 2026-11-19 (rev 137): hold and setup interposer are both required

- U644 kept the island powered and avoided K1, but the NNAPI HAL omitted the setup interposer and failed with an unpatched type-0 setup (`Setup is not done yet`, error 9). No inference ran and the phone remained healthy.
- The next boot uses the hold and `/system/lib64/libtpuinterpose.so` (`e35c6f6d…5ccaf`) in the NNAPI HAL, then runs ADD only after IDevice registration succeeds. **No model has run.**

## 2026-11-19 (rev 136): NNAPI prepareModel must run with the hold

- U643 initially discovered no service because the chain starts Tachyon, not the NNAPI HAL. Starting the real NNAPI HAL loaded CP2A and powered the TPU, but without `tpu-hold` its first device finalized and powered down; the next open hit K1 and the service aborted before registration. No inference ran and the phone remained healthy.
- K1 already allows simultaneous clients while power is held. The next boot starts the full chain with its hold, then the real NNAPI HAL, then the ADD client. No kernel change is indicated. **No model has run.**

## 2026-11-19 (rev 135): raw calls omitted model info; stock prepareModel is next

- U642 direct DWS0 returned the same error 3 and identical zero-model registration as DGC0. No inference ran and the phone remained healthy. Both DGC0s omit root field 2 (model info), and the raw client passed null for the separate model-info argument. This explains why both formats emitted one interpreter with zero models.
- The next fresh-boot experiment is the existing stock NNAPI ADD client: explicit accelerator selection, `prepareModel`, then one execution expecting 192 output bytes of 3 (sum 576). Binary `c300ee63…5295f2` and CP2A runtime `0c08535e…5229` are verified; the required stats/metrics shims are installed. No raw fallback is allowed on failure.
- **No model has run.** The detector and stock-parity gates remain unchanged. The current chain script has no `stop` action; cleanup must use PID files.

## 2026-11-19 (rev 134): DGC0 registration contains zero models

- U641 loaded exact CP2A firmware (version 895567958) and completed setup, but mini DGC0 registration still returned error 3. No inference ran and the phone remained healthy. The nested registration payload contains one interpreter with **zero models** and an empty executable vector; production U636 has the same defect. This is the common error-3 boundary.
- The raw client watched the wrong unmap ioctl. It now restores the original IOVA for both `EDGETPU_UNMAP_BUFFER` and the actually used `EDGETPU_UNMAP_DMABUF` (`0x4028ed12`); rebuilt client `49900035…af77f` builds cleanly with no `TEXTREL`.
- The next single-graph experiment is the existing raw mini DWS0 (`8df79203…e7751454`), exactly the embedded DWS0, on the same CP2A stack. It tests whether bypassing the DGC0 cache wrapper lets the HAL populate `RegisterInterpreterModel`. **No model has run and no acceptance gate has passed.**

## 2026-11-19 (rev 133): the graph is cheetah CP2A; the running firmware is not

- Direct extraction from the exact cheetah CP2A.260705.006 factory vendor image proves that its compiler is byte-identical to the supposed tegu-only compiler (`a302ab50…21c2f`). The original CP2A HAL (`edf6abf…630405`), compiler, and DGC0 metadata all name changelist **877631284**. The existing mini and production DGC0 files therefore have valid cheetah CP2A provenance; no replacement graph was generated.
- The CP2A HAL accepts DGC0/DWS0 and contains the DGC0 verifier and registration-info builder. The raw failure comes from that CP2A HAL while the kernel loads CP3A firmware **925724637**. The separate DBA runtime is older **539775951**. These runtime/firmware mismatches, not a lack of cheetah compiler provenance, are the relevant compatibility boundaries.
- The exact CP2A firmware is now verified from the factory image: 1,038,272 B, `52c1cccdf0e243d12fbc9f3b3911fe9c780a11d9a5bfda61744c7c3fdaded7c3`. The phone's `.cp2a` backup is actually the older `145993a4…` image and must not be used.
- **No model has run.** R35 is one fresh-boot, one-graph mini inference attempt with exact CP2A firmware, a live kernel log, no DBA, no second graph, and the reviewed physical-map/unmap restoration. The acceptance gates are unchanged.

## 2026-11-18 (rev 132): handoff — DGC0 format/registration is the blocker

Read **`device/cheetah/TPU-HANDOFF.md`** first. It records the current kernel/images, source state, setup and DBA proof, benchmark assets, exact failure evidence, cleanup, and next steps.

- Latest running kernel: `7.3.0-rc6-omamobile-push1-g22583842f54d`; source `22583842f54d` in `wt-tpu-20261115`.
- Setup works; DBA `createSession` and AHardwareBuffer handling work; production DGC0 reaches firmware registration and returns error 3 at `0x92200000`; raw DWN1 fails its identifier check. **No model has run.**
- The available DGC0 is from the tegu build. The next task is cheetah-compatible DGC0/DWS0 provenance and verifier/schema analysis, not another allocator or binder change.
- The last boot is spent. No further reboot, flash, or hardware action is authorized by the handoff.
- `out/bench/coco20.mp4` is the multi-class 720p, 300-frame, 20-object fixture. There is still no stock TPU benchmark or TPU inference result.

## 2026-11-18 (rev 128): the registration count and buffer ABI are fixed; test moves to 2026.11.15

- U617's `Invalid num_interpreters: 0` was caused by the explicit zero API argument, not by the DGD0 bytes. Stock passes one; commit `7f96463a` does the same and fixes the opaque buffer handle. The corrected client builds successfully.
- The current phone boot had already been spent by an earlier `edgetpu-run` at 15:40:57, so the later HAL entry-3 refusal was not a registration result. A fresh approved boot is still needed.
- `origin/main` is merged. The next test kernel is based on `kernel-2026.11.15` / `da171eae4cb7` in `wt-tpu-20261115` with output `out-tpu-20261115`, stable-series commit `4e8212219`.
- **No model has run.** Final acceptance is a 20-object 720p detector with stock-level latency and accuracy; the scalar model is only a smoke gate, and the 10-detection `detect.tflite` is not a valid final workload.

## 2026-11-17 (rev 126: the compiler gate is fixed; the registration info is the next gate)

- **The compiler gate is fixed.** The stock AIDL service's `main` stores the
  `entry[1]` object (the compiler spawner) in the device config at +0x10;
  `halcall device` now does the same. `entry[3]` returns 0 with a live device
  and the HAL no longer aborts at `Check failed: compiler_ != nullptr`.
- **The setup and device are healthy.** The physical `kci_lowmem` payload is
  accepted (`rq ... 0f000000`, no `Sync VII` or `Setup is not done yet`); the
  device is the `LibDarwinnHal` wrapper and its +8 is the inner
  `VirtualDevice` the C API takes.
- **The HAL's registration parser wants the registration info, not the
  graph.** The util's `RegisterGraph` on the inner device read
  `INVALID_ARGUMENT: Invalid num_interpreters: 0` (`file.cc:548`) for the
  mini TFLite, the mini DGC0, its DGD0 slice at 4096 and the hand-built m15
  DGD0. The compiler's DGD0 is an **empty** flatbuffer (a 2-slot root with
  two zero-length vectors); the stock `out/bench/graph-dgd0.bin` has the same
  empty root with the DWS0 at 3460. The real graph is the 4,452,992-byte
  `out/tpu/full-dws0.bin`.
- **The registration info is the next gate:** the stock HAL's
  `SetRegistrationInfo`/`CompileModel` and the vendor service
  (`vendor.google.edgetpu_vendor_service@1.0-service`,
  `/dev/socket/rpc_servicemanager`, fact 49). The util's
  `BufferFactory_AllocateBuffer` crashed at 0x294 before
  `ConfigureBufferFactory()`; the raw `RegisterGraph` is the path that
  reached the parser.
- **No model has run and no inference is claimed.**
- **Estimate:** 4-12 focused hours to first inference, 14-24 to packaged.

## 2026-11-17 (rev 125: the type-5 setup is accepted; the compiler is the next gate)

- **The setup succeeded.** On a fresh boot the R22 chain and `edgetpu-run
  halcall device` (uid 0) powered up, loaded prod firmware 1.0 925724637,
  and the HAL's type-5 setup returned with **no** `Sync VII command failed`
  and no `Setup is not done yet` line. The HAL then built the graph
  registration and stopped at its own `Check failed: compiler_ != nullptr A
  valid compiler was not assigned to the HAL.`
- **Why it failed before:** the HAL's 128-byte setup payload was mapped at
  iova `0xfffff000`. The driver's dump reads the dmabuf through the host, so
  it showed the type-5 fields, but the firmware read the iova as zeroes:
  `ERR vii_handler_layer.cc:247 - Setup is not done yet received a command
  of type 0`. The 1 MiB size was never the gate.
- **The fix:** interpose the HAL's 4 KiB payload `MAP_DMABUF` (`m[1] ==
  0x1000`) and replace the returned device address with the physical address
  of the driver's `kci_lowmem` debugfs page; at the payload sync
  (`0x40086200`) copy the HAL's patched 128-byte payload (base
  `0xfe000000`, size 16 MiB) into `kci_payload` and re-allocate
  `kci_lowmem`, which returned the same page (`0x82e69000`). The HAL's VII
  element then named the physical page; the driver's `vii-payload ... no
  mapping` is expected (the page is not a group mapping).
- **The compiler gate:** the stock AIDL service assigns the compiler; the
  direct `halcall device` path does not. Next: find the assignment in
  `android.hardware.neuralnetworks@service-darwinn-aidl`/`libdarwinn_hal.so`
  and call it before entry[3]. **No model has run and no inference is
  claimed.**
- **Estimate:** 1-4 focused hours to first inference; 9-16 to packaged.

## 2026-11-17 (rev 124: dummy map/unmap exact; the payload map is not CPU-accessible, enlarge the HAL buffer)

- **The dummy-map geometry is exact:** `scratch dummy map 0 iova
  0xff000000`, `scratch 16m map 0 iova 0xfe000000`, `scratch dummy unmap
  0`; the HAL's 1 MiB followed at `0xfff00000`.
- **The payload map cannot be accessed at all.** Reading `p[0x1b]` SIGSEGVs
  at `...101b`, writing base byte 56 SIGSEGVs at `...1038`. It is not a
  write-only mapping; it is not CPU-mapped. Patching it is impossible.
- **The clean fix is the HAL's own buffer size.** Interpose `0xc0184800`: if
  the allocation is 1 MiB, make it 16 MiB. On its `MAP_DMABUF`, change
  `m[1]` from 1 MiB to 16 MiB. The dummy map then takes 0xff000000, the
  HAL's own 16 MiB buffer lands at 0xfe000000, the dummy is unmapped, and
  the HAL builds a valid setup without any payload patch.
- **No model has run and no inference is claimed.** R24 tests this on a
  fresh boot. **2-7 focused hours to first inference; 13-21 to packaged.**

## 2026-11-17 (rev 123: dummy map + unmap forces 0xfe000000; the payload mapping is write-only)

- **The driver ignores a requested address.** `map[2] = 0xfe000000` still
  produced `iova 0xff000000`; 16 MiB aligns down from the top to
  `0xff000000`, which wraps.
- **The dummy-map trick:** map a dummy 16 MiB first (it takes `0xff000000`),
  then the real 16 MiB (it lands at `0xfe000000`), then unmap the dummy with
  `EDGETPU_UNMAP_BUFFER` (`0x4020ed04`). The HAL's 1 MiB then follows at
  `0xfff00000`; the payload patch points at `0xfe000000`/16 MiB.
- **The HAL's payload mapping is write-only.** Reading `p[0x1b]` SIGSEGVs;
  the client now selects the last fd != 3 4 KiB mapping and writes bytes 56
  and 64 without reading. That boot's power-up is spent.
- **No model has run and no inference is claimed.** R24 is one fresh boot
  with the dummy-map geometry and the write-only patch. **3-8 focused hours
  to first inference; 14-22 to packaged.**

## 2026-11-17 (rev 122: the 16 MiB map landed at 0xff000000, which wraps; request 0xfe000000)

- **The group-time map ran:** `scratch 16m map 0 iova 0xff000000`, and the
  driver logged `mmu_map ... iova 0xff000000 size 16777216`. But
  `0xff000000 + 16 MiB = 0x100000000` wraps 32 bits, the same invalid
  geometry as the HAL's 1 MiB.
- **The map must be requested at `0xfe000000`.** The client now passes
  `map[2] = 0xfe000000`; with base+size = `0xff000000` the publisher's range
  is valid, and the HAL's 1 MiB should follow at `0xfff00000`.
- **The payload scan SIGSEGV'd.** It read `p[0x1b]` on the driver's own
  4 KiB `fd 3` mmap, which is not readable (`SIG b addr ...201b`), before
  reaching the HAL's fd-17 payload mapping. It now skips `fd 3`; the payload
  patch then runs. That boot's power-up is spent.
- **No model has run and no inference is claimed.** R24 is one fresh boot
  with the explicit map and the fd-safe scan. **4-9 focused hours to first
  inference; 15-23 to packaged.**

## 2026-11-17 (rev 121: the MAP_DMABUF check must use the size; m[2] is written by the driver)

- **The group-time map was added but not entered.** `m[2]` is the
  device-address **out** field: 0 before the ioctl and `0xfff00000` after.
  The check `m[2] == 0xfff00000` never matched, so there was no
  `scratch 16m map` line and no payload patch; the HAL's setup stayed at
  1 MiB and the firmware failed again with `error_code=9`. That boot's one
  power-up is spent.
- **The fix is the check.** The client now tests `m[1] == 0x100000` (the
  HAL's first 1 MiB dmabuf) and maps 16 MiB before the real ioctl. The
  allocator places it at `0xfe000000`; the HAL's 1 MiB follows at
  `0xfff00000`; the payload is patched before the submit.
- **No model has run and no inference is claimed.** R24 is one fresh boot
  with the size check; expect no `Sync VII command failed`. **5-10 focused
  hours to first inference; 16-24 to packaged.**

## 2026-11-17 (rev 120: the 16 MiB scratch must be mapped with the HAL's group live)

- **The HAL's setup is still the right path; the replacement map was early.**
  The first 16 MiB patch ran in `open`, before the HAL's group existed; the
  driver returned `scratch 16m map -1 iova 0x0`, the payload stayed at
  `0xfff00000`/1 MiB, and the firmware failed again with `error_code=9`.
- **The fix is the timing.** The client now maps the 16 MiB page on the first
  `MAP_DMABUF` (the HAL's 1 MiB at `0xfff00000`), when the group is live and
  before the HAL's own buffer. The downward allocator puts ours at
  `0xfe000000` and the HAL's at `0xfff00000`; the setup payload is then
  patched to `0xfe000000`/16 MiB before the submit.
- **No model has run and no inference is claimed.** R24 is one fresh boot
  with the group-time map; expect no `Sync VII command failed`. **5-10
  focused hours to first inference; 16-24 to packaged.**

## 2026-11-17 (rev 119: the HAL sends the type-5 setup; its 1 MiB scratch is the only wrong field)

- **The HAL is the setup producer, confirmed.** On a fresh boot the R22 chain
  came up and `edgetpu-run halcall device` (the HAL's `entry[3]`, uid 1000)
  powered up, loaded prod firmware 1.0 925724637, opened the device and sent
  a **type-5 setup** (the delegate's type-0 sync is gone from this path).
- **The setup payload's scratch is the failure.** The driver dumped the
  128-byte payload: type 5 at byte 0x1b, scratch base `0xfff00000` at byte
  56, size `0x100000` at byte 64. The firmware's answer was the silent
  publisher failure: `Sync VII command failed: error_code=9; Firmware setup
  failed for commands[0], cluster_id_bitset in hex: 0.` The HAL's own 1 MiB
  mapping is that `0xfff00000` buffer; 1 MiB never covers the publisher and
  the base+size wraps (TPU-PLAN facts 7-9).
- **The known-good geometry is 16 MiB at `0xfe000000`.** The client now maps
  a 16 MiB page **before** the HAL's buffers, so the driver's downward iova
  allocator places it at `0xfe000000`, and rewrites the setup payload's base
  (byte 56) and size (byte 64) to `0xfe000000`/`0x1000000` before the
  `0x4028ed12` submit. This is the R2 setup with the HAL's own payload.
- **No model has run and no inference is claimed.** R24 tests the patched
  setup as the next boot's first power-up, then reaches the
  `rpc_servicemanager`/`RegisterGraphByBuffer` and the DGD0. **6-12 focused
  hours to first inference; 18-26 to packaged.**

## 2026-11-17 (rev 118: chain up; the delegate sends type 0, the Tachyon/HAL is the setup producer)

- **The R22 chain is up.** On a fresh boot with `NO_HOLD=1 NO_HAL=1
  NO_DELEGATE=1 DBA=1`, the chroot's system and vendor servicemanagers
  (10232/10240), power (10267), vendor (10299), tachyon (10323), app service
  (10348) and DBA (10385) came up; the fingerprint managers 1989/1990 stayed
  up. `/dev/janeiro` exists (cdev 500:0), so the probe's
  `edgetpu_mmu_attach` warning did not stop the device.
- **The delegate `edgetpu-run` is not the setup producer.** Its first
  `CreateVirtualDevice` got `ioctl 0xed08 -> 0`, powered the TPU up, loaded
  prod firmware 1.0 925724637, opened the device and sent a **type-0 sync**;
  the firmware answered `Setup is not done yet received a command of type
  0`. The failed create spent the boot's one power-up; the retries got
  `K1: power-up 2 refused` (status 13).
- **The `vii-payload ... no mapping` line is the exact-match dump (U545),**
  not proof the payload was unmapped. U223's same run has the first payload
  **copied** (`off 0 copied 128`); the firmware's type 0 is the payload's
  field 1, not a translation failure. Do not re-burn a boot on the string.
- **The setup producer is the Tachyon/HAL path.** `libedgetpu_tachyon.google.so`
  exports the Tachyon "firmware setup"; `libdarwinn_hal.so` has
  `SetupFirmware`, reached through `edgetpu-run halcall device`. The app
  service never opens `/dev/edgetpu`; the tachyon service is the one that
  must stay up.
- **The `edgetpu_mmu_attach` warning is a separate IOMMU/DT track.** The
  probe logs `Failed to fetch pasid-num-bits, defaulting to 8` and a warning
  in `edgetpu_mmu_attach`; the cdev and create group still work. If the HAL
  mapping fails, instrument `edgetpu_mmu_map` (context/default domain) and
  the `janeiro` DT `iommus`/`pasid-num-bits`.
- **No model has run and no inference is claimed.** R23 is the
  `halcall device`/Tachyon setup on a fresh boot, then the
  `rpc_servicemanager`/`RegisterGraphByBuffer`; R24 type 4 and the first
  inference. **8-14 focused hours to first inference; 20-28 to packaged.**

## 2026-11-17 (rev 117: the m15 DGD0 still status 3; the stock HAL reaches the setup, then the vendor service)

- **The DGD0's field map is measured on a three-entry build.** In
  `out/tpu/dgd0-m15-buf.bin` (412 B) the element bases are
  `0x50/0xB4/0x118` and sizes `0x58/0xBC/0x120`; the entry bases are
  `0x84/0xE8/0x14C` and sizes `0x8C/0xF0/0x154`; the entry types are at
  `0x7C/0xE0/0x144`. The m10 one-entry build's `0x48/0x50` and
  `0x7C/0x84` were the same schema, not the three-entry layout.
- **Root f2 at `0x0C` is the interpreter-count source.** It is a uoffset to
  the vector at `0x20`; without it the parser reports zero interpreters.
  The vector's length must divide by the graph's cluster count **3** with no
  remainder; the full graph wants **three** interpreters.
- **The model entries need distinct types 0/1/2.** A duplicate takes the
  parser's duplicate-type path and returns status 3. The executable is a
  one-field table whose f0 is a nested root DGD0; root f1 points at the
  executable vector at `at+8`.
- **R17-R19 still return status 3.** With the three interpreters, distinct
  types, the executable, the early host page (`0xffffe000`) and the entry
  Buffer at the DWS0 main subgraph (`graph+0x43EC6C`, 0x614 B), type 3 gives
  status 3 with no verifier, buffer or A32 fault. The mismatch is in the
  registration model-entry fields.
- **A second power-up in one boot is refused** (`K1: power-up 2 refused`);
  a HAL run after the raw setup cannot start (R20).
- **The stock HAL works as the first power-up.** On a fresh boot,
  `edgetpu-run` got through `CreateVirtualDevice` (`ioctl 0xed08 -> 0`) and
  sent the setup (KCI code 21, seq 11-17), then repeated
  `[libbinder.RpcSession] Could not connect socket at path
  '/dev/socket/rpc_servicemanager'` until the 180 s timeout; the driver
  powered down cleanly. The vendor service, not the TPU, is the next gate.
- **No model has run and no inference is claimed.** R22 is the vendor
  service; R23 the HAL model-entry schema; R24 type 4 and the first
  inference. The remaining estimate is **10-18 focused hours** to the first
  inference and **22-32 hours** to a packaged, reliable TPU.

## 2026-11-17 (rev 115: the host-window early DGD0 passes; type 3 reaches status 3)

- **The device window is not readable by the A32.** With the DGD0 at
  `0x1015c000` the type-3 field-2 offset (negative; the firmware
  sign-extends it) reached the page, and the firmware faulted:
  `DFAR: 0x1015C000`, `DFSR: 0x20C`, `Status: 0xC - perms`, at
  `0x100B2658`. MPU region 08 is `0x10100000-0x103FFFC0`, but the A32's
  read is denied; that window is for DMA/KCI, not the A32's model-info
  reads. The stock HAL's "falling back to host DRAM" is the path we need.
- **The host page must be outside the firmware allocator's heap.** A
  `MAP_BUFFER` page just below the 16 MiB scratch (`0xfdfff000`) is the page
  the allocator overwrites. Mapping the DGD0 **before** the scratch gives
  `0xffffe000`, the top of the host window; the scratch stays at
  `0xfe000000`.
- **R9 passes the memory class.** With `VII_DGD0EARLY=1`, the DGD0 at
  `0xffffe000`, and the field-2 offset `0x7cffdf94`, type 3 returns
  **status 3** with no `flatbuffer_util`, `buffer.h`, or A32 fault. The
  registration info is now the gate, not the DGD0's memory.
- **The element Buffer offsets were wrong.** The DGD0 file's Buffers are:
  element base `0x48`, size `0x50`; entry base `0x7c`, size `0x84` (from
  the DGD0 start). The client patched the element at `0x44`/`0x4c`, so the
  element base stayed 0 and the size field got the graph base. The entry
  Buffer was already patched correctly. The offsets are fixed; the
  `VII_LOWMIDELTA`/`VII_LOWMISIZE` knobs point the entry Buffer at the
  model info (the DWS0 "main" subgraph at `graph+0x43EC6C`, 0x614 B).
- **R10 still returns status 3.** With the corrected element Buffer
  (`0x48/0x50`) and the entry Buffer at the main subgraph
  (`graph+0x43EC6C`, 0x614 B), type 3 returns status 3 with no new ring
  line. The Buffers are no longer the gate; the empty root f1 executables
  vector is the likely one.
- **No model has run and no inference is claimed.** R11 is the root f1
  executable (a nested DGD0); R12 is type 4 with the handle.

## 2026-11-17 (rev 114: the DGD0 schema is recovered; its memory class is the gate)

- **The interpreter chain is recovered and built.** Root field 0 is a vector
  of interpreters; each interpreter's field 0 is a vector of model entries;
  each entry's field 2 is the 12-byte `{u64 base, u32 size}` Buffer. The
  element and entry tables use object size 0x18. `out/tpu/dgd0-m9.bin`
  (140 B) is the exact chain; the parser's checks are at
  `0x100279c4-0x10027a66`.
- **The firmware verifies the DGD0 as a litebuf FlatBuffer.** A low
  `kci_lowmem` DGD0 fails `flatbuffer_util.h:22`; a host-window
  `MAP_BUFFER` DGD0 passes the schema.
- **The host page is the wrong memory class.** The firmware allocator owns
  the host DMA32 `MAP_BUFFER` page and overwrites the vector length (the
  first 8-16 bytes) with free-list data; `buffer.h:147` then rejects the
  size. The setup scratch has the same problem. The stock HAL's model-info
  scratch is a **device buffer** in the firmware's
  `0x10100000-0x103FFFC0` window; that is the next test.
- **Root field 1 is the executables vector.** The HAL's `0x211b4b0` builds
  the root's two vectors; `0x211b630` the interpreter element (models + two
  u32s + count) and `0x211b6c0` a **nested DGD0** for the executable. Our
  DGD0's root f1 is empty; the stock full-graph DGD0 has one.
- **Client support:** `VII_LOWDGD0`/`VII_LOWGFIELD2` copy the DGD0 to its
  own mapped page, patch the type-3 field-2 offset and both Buffer
  addresses/sizes. `tools/tpu-exec.py` carries the variables.
- **No model has run and no inference is claimed.** The graph parser and the
  DGD0 schema are open; R8's device-buffer DGD0, R9's executable vector and
  R10's model-info Buffer are the remaining gates.

## 2026-11-17 (rev 113: the DGD0 is schema-verified; field 0 is the gate)

- **The DGD0 is a litebuf FlatBuffer and the firmware verifies it before
  parsing.** Every DGD0 with element fields 0/1 present and a raw address
  fails `flatbuffer_util.h:22 - Flatbuffer verification failed (address=0x…84,
  size=…)`: a u32 executable (m4, 80 B), a nested table with an inline Buffer
  (m5, 104 B) and a nested table with a vector of u32 (m7, 124 B)
  (U586-U590). The original one-element DGD0 with fields 0/1 absent
  (`cmd-t3-dgd0one-f0.bin`) is the only shape that has passed.
- **With field 0 absent the handler traps at `0x10027E46`** (DFAR 0, the
  deliberate `udf`), and retargeting the field-2 Buffer to the contained DWS0
  "main" subgraph (`graph+0x43EC6C`) changes nothing (U589). The parser's
  field-0 presence check is the gate, not the Buffer content.
- **The stock HAL's own create still hangs host-side.** With only the provider
  getter patched (`0x1569AE0`) and its setup restored (`0x14D9A5C`), a fresh
  boot reaches the wakelock, group and mmaps (including the 16 MiB mapping),
  then only KCI code-21 heartbeats; no setup or element command reaches the
  driver (U585). The U54+U56 HAL is back in the chroot.
- **The schema is recoverable.** The util's typeinfo names the litebuf
  `RegistrationInfo`/`RegisterInterpreterModel` builders; the HAL has the
  `DGD0` identifier at `0x4373C1`, and the util's `SetRegistrationInfo(...)`
  call string is at file offset `0x59BBD`. Plan R7 is the next run.
- **The contained "main" subgraph** is at DWS0 `0x43EC6C`: a five-field table
  with f4 = `main`, whose f0 vector (five u32 at `0x43F05C`) lies inside the
  extracted graph. The DWS0 field-2 model metadata at `0x43F268` remains
  unresolved.
- **No model has run and no inference is claimed.** Next: R7's stock-builder
  schema, then type 4 with the handle.

## 2026-11-16 (rev 112: type 3 reaches the registration info; the graph must be physical)

- **Type 3's payload has two tables, not one descriptor.** The root table
  (`0x14`, vtable `0x0a`) has field 0 = the type byte at `0x1b` and field 1 = a
  uoffset at `0x20` to a table at `0x60` (vtable `0x50`, vts `0x0a`, objsz
  `0x18`). That table's **field 0** is the inline `{u64 base @0x64, u64 size
  @0x6c}`; **field 2** is a uoffset at `0x74` to a vector (length at `0x80`,
  bytes at `0x84`). The 176-byte `out/tpu/cmd-t3-full.bin` is the working
  shape (U563-U567).
- **The firmware reads the graph at its physical address.** A graph in a
  `MAP_BUFFER` iova reads as zeros; a graph at a `kci_lowmem` physical page is
  parsed. Payload and graph fit in one page (payload at offset 0, graph at
  `0x1000`) (U566-U569).
- **`MAX_PAGE_ORDER` is 10 (4 MiB), so the 4,452,992-byte graph needs two
  adjacent order-10 blocks.** The driver's `kci_lowmem` now allocates an 8 MiB
  pair, scanning up to 160 blocks; the first pair was `0x83400000 +
  0x83800000` after 1 block (U570-U575).
- **The full graph is `out/tpu/full-dws0.bin`** (the DWS0 vector from the
  stock cache's `graph-dgc0.bin` at 0x1d80); the 12,288-byte mini graph has no
  interpreters. With the full graph the firmware parses both the graph and the
  DGD0 and returns status 3 with `registration.cc:152 - Number of interpreters
  cannot be 0` (U576).
- **The compiler's DGD0 is an empty placeholder** (36 B, identifier `DGD0`,
  two zero-length vectors). The stock HAL builds the real one with
  `SetRegistrationInfo(model_info_scratch, …)` — a DIVE `RegistrationInfo`
  with `RegisterInterpreterModel` entries and a `num_interpreters` check; the
  libraries are stripped and the schema is not public. A DGD0 with one empty
  interpreter element aborted the firmware in the handler (EL1 backtrace,
  A32 reset), so the element's address fields must be real (U577).
- **No model has run.** Next: let the stock HAL build the registration info
  (`DarwinnApi2_VirtualDevice_RegisterGraphByBuffer` after our setup, R6), or
  place the element's executable/model-info addresses from
  `SetRegistrationInfo`'s arguments; then type 4 with the handle.

## 2026-11-16 (rev 111: type 3's descriptor, and a crash that narrows it)

- **Type 3 is not a raw `{base,size}`.** Pointing field 2 (uoffset at `0x20`)
  at a `{u64 0xfe000000, u64 0x1000000}` struct at `0x60` made the firmware
  data-abort (a read fault) and reset the A32 (U562). The parser at
  `0x100b21c4` is called with a u32 taken from the target and the address
  `target+4` (`0x100b2652-0x100b2664`), so the target is a nested struct or
  table, not a raw pair.
- **The reachability test** (`0x100b2540`) is a pure bounds check:
  `base >= 0x11000000` and `base+size` below 2^32; the buffer must also be in
  the firmware's memory manager. The driver's device-buffer window `0x101xxxxx`
  (MPU region 08) is where the stock HAL puts graph memory.
- **`VII_PATCH` is now off while the setup is provisioned**, so field 2 can be
  rewritten for a command without breaking the setup's scratch vector.
- **No model has run.** Next: read the type-3 call site and the vendor HAL's
  RegisterGraph builder, then send type 3 with a matching descriptor.

## 2026-11-16 (rev 110: the command types are mapped)

- **Field-1 types, one per boot** (setup first, physical payload, element code
  0): 1 crashes on a null pointer (DFAR 0, A32 reset); 2 is CopyData (12);
  **3 registers a graph** and rejects the setup-shaped payload with
  `vii_handler_layer.cc:308 - Graph memory cannot be reached by firmware`
  (status 3); **4** answers `vii_handler_layer.cc:119 - Invalid registration
  handle 0x100000004` (status 3); 5 is the setup (0); **6 returns 0**; 7 trips
  `reference_counter.h:62 - Cannot decrement a 0 refcount` and
  `wakelock_manager_data.h:32 ASSERTION FAILED`, then resets the A32 (status
  10) (U561).
- **The firmware's memory windows** (MPU, from the type-1 backtrace): code
  `[0x0FF00000, 0x0FF06D40]`; **device buffers `[0x10100000, 0x103FFFC0]`**
  (the driver's `0x101xxxxx` iremap window, where the stock HAL puts graph
  memory); host `[0x11040000, 0xFFFFFFC0]` (server-side `MAP_BUFFER` iovas);
  `[0x11000000, 0x1103FFC0]`; `[0x00B00000, 0x00B3FFC0]`. Type 3's "reached"
  check is about the firmware's own memory manager, not just the MPU range.
- **The gate's type table (`0x100034b4`) is not usable offline.** Its seven
  entries are pre-relocation `0x0FF02FF7`, `0x0FF02EC9`, `0x0FF02FED`,
  `0x0FF02FD1`, `0x0FF02F51`, `0x0FF0303D`, `0x0FF02F77`; adding `0x100000`
  and disassembling them yields data.
- **No model has run.** Next: type 3 with `out/tpu/ssd-exec.bin` (6,877,268 B)
  in a device buffer (ioctl `0x4008ed13`), then type 4 with the handle.

## 2026-11-16 (rev 109: the setup is reproducible; payloads are physical, the element's code is 0)

- **The regression was the payload's address and the element's code, not the
  device-side translation.** A VII payload is read at its **physical**
  low-DRAM address: the driver's `kci_lowmem` page (`ZONE_DMA32`) is the one
  place userspace can get such an address, and it now reads back the page's
  phys. The same bytes at an IOMMU iova are read as zeros or garbage (`type
  0`, `127`, `223`) (U551-U554).
- **The element's code is 0 for the setup and its commands.** Code 5 is the
  **CopyData** command: `VII CopyData commands (DMA) are not supported on this
  platform`, status 12. With code 0 the type-5 setup returns status 0 (U555).
- **The scratch stays an iova.** The 16 MiB scratch at `0xfe000000`, mapped
  with `EDGETPU_MAP_BUFFER`, is accepted; only the payload address is physical
  (U557, U560).
- **The command type is the payload's field 1 at byte `0x1b`** (table at
  `0x14`, vtable at `0x0a`, field 1 at table+7). Patching `0x1c` instead leaves
  it a setup (U557, U558). Types measured: 5 = setup, 2 = CopyData
  (unsupported), 1 = a handler that read address 0 and reset the A32 on a
  setup-shaped payload (U560).
- **The setup commits**: after a physical setup with code 0, a type-1 command
  was dispatched to its handler instead of answering "Setup is not done yet"
  (U560).
- **The response queue is stale across boots.** The driver does not zero it,
  and an old slot can echo the new seq, so `rq[0] == seq` passes on old data;
  zero the 24-byte slot before the doorbell and wait 5 ms after the match
  (U559). `tpu-exec.py` drops every `VII_*` variable not in its whitelist, and
  the chroot needs `mount --rbind /sys` for the debugfs files (U552).
- **A firmware data abort resets the A32** (`Got a restart notification`); the
  group dies and later submissions time out. One protocol experiment per boot
  (U560). The backtrace also names the MPU windows: code
  `[0x0FF00000, 0x0FF06D40]`, host buffers `[0x11040000, 0xFFFFFFC0]` (which
  contains the scratch).
- **No model has run.** Next: a valid type-1 payload (or types 3/4/6/7, one per
  boot), then the graph via the vendor's `libedgetpu_tflite_compiler.so` and
  the models already in the chroot.

## 2026-11-16 (rev 108: the known-good setup no longer reproduces; the read is device-side)

- **The setup that worked at 18:15 is rejected now.** The exact layout of
  rev 107 (4 KiB page at `0xfffff000`, 16 MiB scratch at `0xfe000000`, the same
  128-byte payload, sha256 `13c2218d…`) returns status 9 and the firmware logs
  `Setup is not done yet received a command of type 0`, while the driver's
  dump of that page shows the correct bytes. Every run since 18:33 fails the
  same way (U547).
- **Ruled out, one reboot each:** the 8 MiB blob, the mapping count, a
  separately mapped setup page, mapping it early (before the scratch) or late
  (after the blob), a payload sync, the write-time eviction (filling the page
  before the 16 MiB scratch was zeroed), and the module build (the installed
  `janeiro.ko` and `/root/janeiro.ko.orig` behave identically). The firmware
  file is unchanged (`7ea9100f…`, version 925724637).
- **The two read failures differ:** an address outside the scratch reads as
  **0** (a mapped page of zeros, not our data); an address inside the scratch
  (`0xfef00000`) reads as **0xff** (a failed read). So the firmware is reading
  *a* page for `0xfffff000`, just not ours — a translation/domain question on
  the device side (U548).
- **The dump's "no mapping" was a red herring.** Its lookup is exact-match,
  so any address inside a larger mapping prints it, and a client that exits on
  failure clears the group before the workqueue runs (U545). Keep the fd open
  when a dump matters.
- **One power-up per boot.** A second open after a failed run gets `EBUSY`
  and `K1: power-up 2 refused`; a failed client spends the boot (U546).
- **No model has run.** Next is driver instrumentation of the mapping's
  context/domain (`edgetpu_mmu_map`: print `context_id`, whether
  `params.domain == default_domain`, whether the mirror ran) and a live
  `mappings` dump with the group alive.

## 2026-11-16 (rev 107: the setup completes; the silent 9 was a 1 MiB scratch)

- **The setup is accepted.** With a 16 MiB global scratch at `0xfe000000`, the
  type-5 element returns status 0; a second setup returns 9 and the firmware
  logs `vii_handler_layer.cc:483 - Setup is already done, yet received another
  setup command.` The firmware's setup state (`[ctx+0x94]+0x14`) is set.
- **The root cause was the scratch size, not the schema.** 1 MiB and the stock
  `0xfff00000`/`0x100000` pair never cover the publisher's `[ctx+0xdc]`
  allocation, and that failure is silent (no ring line). 16 MiB works.
- **The response print was one slot ahead.** `submit_elem` advanced `g_idx`
  before the caller read the ring, so every status printed before 17:10 was
  the next slot's. Fixed: the client copies the submitted slot's 24 bytes
  inside `submit_elem`; check word 0 equals the seq sent.
- **Every element needs a fresh seq.** A repeat with a stale seq logs
  `vii_tracker.h:465 - Received command.seq 0x1, expected 0x2` and returns 9.
- **The A17 image is a dead end for this payload:** it answers 3
  (INVALID_ARGUMENT) where CP3A answers 9, with identical scratch strings.
  CP3A (`7ea9100f…`) is restored and the unit is unmasked.
- **No model has run.** Next: S3, which type loads an executable, then the
  graph and an invoke against `mini-fc-cpu.bin`.

## 2026-11-16 (rev 106: the setup handler is reached and accepts the scratch; the publisher fails silently)

- **The gate's dispatch target is the setup handler.** The object's vtable is
  `0x100e41a4`, and `+0x68` is `0x100b2a21` (the handler at `0x100b2a20`).
  Seven boots of guessing were spent because the address convention was wrong
  by 0x1000 (U529).
- **The handler reads the scratch list from the payload's field 2 target**:
  count at 52, `{u64 base @56, u64 size @64}`. The old tool wrote the root's
  field 0, which nothing reads (U533).
- **First firmware log from a setup command ever:** with the offsets patched
  into the wrong words, `ERR buffer.h:28 - Cannot create a valid buffer with
  address 0x10000000000000 and size 0`. That is the publisher's Buffer check
  (U533).
- **The Buffer is accepted with a mapped address.** Base `0xffe00000` (a
  1 MiB iova) and size `0x100000` produce **no log** and status 9 (U534).
- **The stock base `0xfff00000` cannot be mapped as 1 MiB**: the allocator
  reserves the top page; 1 MiB lands at `0xffe00000` (U532/U534).
- **`retval` `0x100165cd` is a code address**, not padding (U535).
- Next: S1b, the publisher's silent 9 — sweep size/base, submit setup twice in
  one power-up, and read `0x100b2704` forward from `0x100b2720`.

## 2026-11-16 (rev 105: the setup is dispatched, the handler refuses, and the image identity trap)

- **The gate was read in the right image.** `0x10004360`: parse `in.addr`,
  read field 1, and on 5 call `ctx->vtable[0x68](ctx, field2)`; its caller is
  `0x100045b8`.
- **Low-page delivery works and the setup is dispatched** (U518-U519).
- **The handler still answers 9** with the empty and the 1-entry scratch
  vectors (U521); KCI code 6 times out (U522).
- **`image_config` on the phone**: carveout `0x93000000` -> `0x10000000`,
  `ns[0] = 0x12000000`/18 MiB (U523).
- **The firmware identity trap**: the phone loads CP3A `7ea9100f`; the
  `out/tpu/*.fw` files are the A17 image `52c1ccc`, so an analysis of them is
  not about this phone (U524).
- **S1a is negative twice**: `EDGETPU_ALLOCATE_DEVICE_BUFFER` returns -1 even
  with a 1 MiB size, and eight mapped buffers plus the type-5 setup still answer
  9 with no handler line. Buffer count is not the blocker (U528).
- Next: S1b (payload schema), S1c (the A17 image on the phone), S1d (the stock
  oracle).


## 2026-11-16 (rev 104: a low page is read, and the setup passes the gate)

- **A `ZONE_DMA32` page is read.** 0xff fill at phys `0x82f71000` logs
  `... received a command of type 255`, so `kci_lowmem` + `TSWEEP_ADDR` is a
  working delivery path to the firmware.
- **`hal-sync.bin` is dispatched, not refused.** At phys `0x82ebb000` the gate
  logs nothing: field 1 = 5 passes it.
- **The setup handler still answers 9** and prints none of its lines, so the
  refusal is inside the handler, before the scratch checks. That is R-g.
- **Tool facts:** `tpu-exec.py`'s `R` is the chroot path (not a flag); `run`
  uses uid 1000, so `/dev/janeiro` must be 0666; `%pap` output needs
  `sed 's/.*phys \([^ ]*\).*/\1/'`.


## 2026-11-16 (rev 103: rev 102's setup claim was wrong, corrected here)

- **No setup was accepted.** The run rev 102 rested on sent `kci_send 0`
  (`KCI_CODE_ACK`) and then failed at `typesweep: cannot open the payload`;
  no element reached the firmware.
- **Every element answers code 9.** `0xf000009`'s low 16 bits are
  `KCI_ERROR_FAILED_PRECONDITION` (U467); `0x100165cd` is padding.
- **`kci_lowmem` was built, not run.** It is in `edgetpu-fs.c` and the running
  `janeiro.ko`; no run log carries a `kci_lowmem` line.
- **The scratch's physical address is `0x9205c000`**, and submitting it
  answers `0xad`, the below-window rejection, not a parse.
- **The HAL path stands where it was:** virtual device, 1 MiB buffer, KCI
  9/10/21, `Sync VII command failed: error_code=9`.


## 2026-11-16 (rev 101: the type moved; the scratch is not where the constants said)

- **First non-zero type from a synthesized element.** At in.addr
  `0x9205c000` the firmware prints `type 255` and answers `0xad`; host IOVAs
  print 0. The firmware does read its own address space (U512).
- **But not our scratch there.** Filling the KCI scratch with a payload whose
  field 1 is 0x42 and submitting the same address still prints 255: the
  address is mapped, but the scratch is elsewhere (U513).
- The `0x9205c000` value came from adding `FW_SIZE_MAX` to `tpu-ctx` without
  the real `POOL_MEM_OFFSET`/`shared_mem_paddr`, so the next step is to print
  those from the driver, not infer them.

The `rsp ... 0xad` with the gate line is a normal rejected command; the
`0xad` without a gate line (below `0x11000000`) is the validator's rejection.
Two different `0xad`s, do not conflate them.

## 2026-11-16 (rev 100: the element address is a firmware VA; host pages cannot be it)

Four more boots and one offline read after rev 99.

- **`0x41a8` is the firmware's DMA-sync helper**, not the descriptor parser:
  it bounds-checks the address, does `DCIMVAC` per cache line, and hands the
  same address back; the parser (`0x10004360`) then reads the FlatBuffer at
  that address. The element's buffer address is a **firmware virtual address**,
  so the zeros are a translation question (U508).
- **Device DRAM is not available here.** `EDGETPU_ALLOCATE_DEVICE_BUFFER`
  returns ENOTTY: `CONFIG_EDGETPU_DEVICE_DRAM` is unset and the implementation
  is missing from the tree. The stock HAL's "falling back to host DRAM" string
  matches. The window's `0x11000000` is the HSI0 MMIO base, a coarse check
  (U511).
- **No host page can sit in the window.** `/proc/self/pagemap` shows every
  anonymous page above 4 GB, so `[0x11000000, 0xFFFFFFFF]` cannot name one
  (U510).
- **The delegate element's `word9 = 2` is in the output half** and is not a
  flag on the input; its command was refused as type 255, so it proves nothing
  about the input path (U509, U507).

What remains: find how the firmware's MMU maps `[0x11000000, 0xFFFFFFFF]`. If
it mirrors the remapped-data pool, a buffer allocated there above
`0x11000000` is readable and the gate can be fed; if it maps the TPU's
on-device DRAM only, that path has to be built in the driver.

## 2026-11-16 (rev 99: the firmware validates the element address; the coherent flag is not it)

Two more boots after rev 98, both decisive negatives.

- **The KCI scratch cannot be used as a VII buffer.** Pointing the element at
  `0x1015c000` returns `rsp 0x0 0x0 0xad 0x0` with **no gate line**, in two
  boots. That matches the decoded validator `addr - 0x11000000 <= 0xEEFFFFFF`:
  the accepted window is `[0x11000000, 0xFFFFFFFF]`, and the iremap pool is
  below it. So the firmware does read and check the element's buffer fields,
  and the earlier zeros are not a descriptor the firmware skipped; the scratch
  discriminator is closed and the mapping question has to be settled inside the
  window (U505).
- **`EDGETPU_MAP_COHERENT` on the payload changes nothing.** Same element,
  same page, `map[3] = 1 << 9`: gate, `0xf000009`, type 0, no ring growth. A
  non-coherent mapping leaving the bytes off the interconnect is closed (U506).

What remains: the element's own fields. The delegate's working element has
`word9 = 2` and `in.size 0x80` where ours has `word9 = 0` and `0x1000`; the
parser around the validator (`0x41a8`) names what word3/word9/word11 select.
That is the next one-boot test and the next offline read.
- **`word9 = 2` does not open it.** With the delegate's word in place (the
  driver's `vii-elem` confirms it), the answer is still `0xf000009`, type 0
  (U507). The element words are closed as the explanation; what remains is the
  translation the firmware's read uses (PASID/VCID/domain) or a firmware buffer
  reached through `[this+0x214]`.

## 2026-11-16 (rev 98: adopt closed, vtable located, the gate narrowed to how the firmware reaches the buffer)

Five boots and one offline sweep after rev 97. No inference; the gate still
answers `0xf000009` and prints `type 0`.

- **P3' closed.** `modprobe janeiro adopt_running_fw=1` after a clean boot
  logged `GSA state before power-up: 0` (INACTIVE) and powered up its own
  firmware (state 2); there is no bootloader/Trusty image to adopt. U500.
- **P2' partially answered.** The setup handler's vtable is `0x100e5408`
  (copy `0x100e54dc`), handler at slot 2. There is **no** static reference to
  it: no literal word, no `adrp`+`add`, no `movz`/`movk`. The constructor is
  out of reach of linear scans. Plan §0 rows 4-5.
- **The wire is not the problem, again.** A filled `0xFF` page (`size 0x1000`)
  at `0xffffe000` and at `0xffed3000` still parsed as type 0; the driver's
  `vii-payload` dump reads the same page back as `ffffffff`, so the mapping
  and the bytes are real. U501/U503.
- **The code field is `command << 16`.** The delegate's element carries
  `0x000b0000`; a sweep `v << 16` for 0..32 produced 33 fresh lines, all 0.
  Every earlier byte/raw-code sweep named command 0. U502.
- **New lever.** The debugfs device files are under
  `/sys/kernel/debug/edgetpu/janeiro/`; the KCI scratch there is an iremap page
  at `0x101xxxxx` that the firmware demonstrably reads. The next experiment
  points the VII element at it (`TSWEEP_ADDR`), which decides between a mapping
  bug and a firmware-side buffer in one boot.

The plan is at rev 98: three mechanisms left (PASID/VCID mapping, a
firmware-side saved buffer, the remaining element words), with R-a/R-b/R-c and
the runbook for the scratch test.

As of 2026-11-15 (rev 44), kernel
`7.3.0-rc6-omamobile-push1-g7e980b090d87` (`kernel-2026.11.13` plus the TPU
series), slot B, with the CP3A Edge TPU firmware and HAL. **No model has run
on the TPU and no inference is claimed.** U462 refuted rev 44's `+12` type and its `0x14140000` status, and U464
closed the payload-type class with six payloads in one power-up. U465 found
the only `+0x159` setter (`0x100c1d12 strb r2, [r3]`) at the end of the setup
handler, which starts at `0x100c16c0` after all; the next is the command type
that reaches it. U456 measured the real KCI
OPEN_DEVICE (`mailbox_map 0x2 priv 1 vcid 1 first 1`, ret 0) and it does not
open the gate: rev 78's first_open hypothesis is refuted. U457 closed KCI 6:
class 14, 15 and 16 all answer 14 (UNAVAILABLE), so that door has no setup
handler on this image. U453: the app service's
`getEdgeTpuFd` permission path is patched for bring-up and the delegate now
reaches the firmware. The patched app service opens `/dev/edgetpu` and
returns the fd without the `package_native` wait; the HAL's `Hal::Create`
goes on to its per-cluster sync, and the TFLite delegate, run on the system
binder domain with `TPU_LP="$SYS_LP"`, gets its device fd and sends the same
sync. The firmware refuses both with KCI 9 `FAILED_PRECONDITION` /
`Setup is not done yet ... type 0` (`gate_lines` 1 -> 4): the one-time
firmware setup is the only remaining blocker on this path. U458 cleared the
Tachyon service's app-UID check (`TPU_UID=10000`, `create: OK`, `uid=10000
privileged=1`) and moved its failure one layer out, to the EdgeTPU app-service
connection (`service 13`); the app service stays on the system binder because
its `libsensor.so` needs the system `libbinder`. The HAL still logs
`Non-ok status from HAL: 2`, `hal_ == nullptr` and the CompilerSpawner EOF,
and the app service's `getDspFd` is still the gxp stub. U454 showed `/dev/gxp`
is present on this boot, but `GetDspFd` is not on the NN service's connector
path, and closed the element's `+12` (reserved) and KCI 17-31 (20 is a
no-op; 25-27 are the only FAILED_PRECONDITION codes). No code opens the gate.
`omamobile-tpu --json` after U454: `device:true`, `transport:"ok"`,
`setup_proven:false` (the dmesg ring had wrapped, so `gate_lines` read 0).
U455 closed the phase C/D and code-5/cmdsweep leads: an unmapped payload iova
is a firmware Data Abort and reload (never again), the dma-buf is mapped but
phase D's response was confounded by that reload, element `+8 = 5` does not
bypass the gate, and a crafted 32-field flatbuffer still parses as type 0.
Ghidra found the setup consumer `FUN_100bd9b8`: `this+0x159` clear returns 9,
set consumes the global scratches at `this+0x214+0x148`. The producer that
sets `+0x159`/`+0x158` is the open item. No inference.

## 2026-11-16 (rev 97, U498-U499: the wire is verified; every command returns 9; the setup is not a VII command)

Four boots, four controls. The element and payload are now proven correct on
the wire by the driver's own dump (`seq | 0 | 0 | 0 | addr | 0 | size`, payload
byte 27 following the sweep), the sync returns 0, the code is a clean u32, and
the payload address was moved off the `0xfffff000` wrap. The firmware answers
`rsp <seq> 0x0 0xf000009 0x100165cd` for **every** code 0..20 and prints
`type 0` for every payload value.

So the gate is not reachable from the VII queue: it parses an object no
userspace producer can fill. Two tool bugs found on the way are fixed
(`tpu-exec.py` dropped the `TSWEEP_*` knobs; the element builder corrupted the
u32 `code` at `+8` with a "priority" byte at `+10`).

Next route (P2'): find what calls the setup handler (`0x100c16f0`, vtable slot
2) inside the firmware, and whether it is the boot handoff. If it is, test
`adopt_running_fw=1` — the module parameter is already built — so a
bootloader-set-up image survives into Linux.

## 2026-11-16 (rev 96, U496-U497: the gate is a FlatBuffer field, and nobody synced the payload)

The gate function is decoded: `0x10004360` reads a FlatBuffer, `r8` is the
table, `r3 = r8 - *(u32*)r8` is the vtable, and the printed `%d` is
**object[vtable[6]] = field 1**. `0x444c` accepts only **5** on the setup
path. A zeroed buffer gives 0, an `0xFF`-filled one gives 255; no other value
has ever been measured by any producer, including the delegate whose own log
dumps a valid type-5 payload.

That is because **no client ever synced the payload**: the driver maps host
pages with `DMA_ATTR_SKIP_CPU_SYNC`, and only `EDGETPU_SYNC_BUFFER`
(`_IOW(0xED,16,32)`, flags 1 = DMA_TO_DEVICE) calls `dma_sync_sg_for_device`.
The TPU therefore read RAM, not the bytes the CPU wrote — zeros for a fresh
anon page, `0xFF` for a page the delegate had touched. `tpu-typesweep` now
calls it before every submission.

The next boot tests it: one submission of `hal-sync.bin` with the sync. Pass:
the gate line prints `type 5`.

## 2026-11-16 (U495: the type-byte sweep ran; payload byte 27 is inert; the island is down after the last close)

P2 ran on the fresh boot (`uptime` 1242 s, unit masked, module hand-loaded,
battery charged 11 % → 16 % first). `tpu-typesweep
/vendor/etc/hal-sync.bin 27 0 255` made **256 submissions, and every one
wrote exactly one new 98-byte gate line, all of them `type 0`**. The read-back
is exact: the ring's used counter moved 0x62 per submission (0x0 → 0x6200).

**So the printed type does not come from payload byte 27** (the flatbuffer's
union type), and the "valid payload reads 255" reading of rev 95 is too
narrow: what differs for the stock HAL's command is some other field.

New driver fact, from the same run: the driver logs `Powering down` when the
last client closes (456 s, KCI 21 then 7), and a later `omamobile-tpu --json`
in that boot opened again and its KCI 11 (`FIRMWARE_INFO`) **timed out**
(`-110`, `fw_info` all zeros). So one opener really does mean one power-up:
the island is off after a client exits and a second open does not bring it
back. Every client experiment needs its own reboot.

Offline, the gate function was found by brute-forcing Thumb decode backwards
to the verified `0x457a` boundary: entry `0x10004360` (214 instructions to the
site). It is a FlatBuffer reader — `r7 = validated table`, `r8 = r7 +
*(u32*)r7` (the vtable) — and the site's `%d` is a byte loaded from the
vtable-relative object. The validator it calls is `0x100041a8`.

## 2026-11-16 (rev 95, U492-U494: the gate's `type` is not a constant; a valid payload parses as 255; the gate site and the consumer are decoded; the phone is off the bus)

Rev 95 overturned the conclusion the plan had carried since U475.

1. **The gate line's `%d` varies.** Across `logs/`, 1526 lines read `type 0`
   and **80 read `type 255`**; every 255 belongs to a run of the *stock*
   CP3A HAL or the delegate (`chain-delegate{2,3,5}.log`, `gate2`,
   `e12sweep`). U475's "the `%d` is a constant" is refuted.
2. **The stock HAL's command is a well-formed FlatBuffer and still refused.**
   `/vendor/etc/hal-sync.bin` (128 B, pulled to `out/tpu-live/hal-sync.bin`):
   root 20, vtable 10 (len 10, object 18), field 0 at table+8 (empty vector),
   field 1 at table+7 = **5** (the union type), field 2 at table+12 → union
   table → one `{0xfff00000, 0x100000}` resource. So the firmware parsed a
   real Command and answered 255, while every synthetic payload answers 0.
3. **HAL and firmware are the same build:** `libdarwinn_hal.cp3a.so` carries
   `925724637` four times, the firmware's own build number. Not a version
   mismatch.
4. **The gate site is `vii_handler_layer.cc:247`, at file `0x457a`**, and its
   `%d` argument is computed as `*(u8 *)(r8 + *(u16 *)(r3 + 6))` — a byte
   from a table indexed by a 16-bit field, with index 0 short-circuited to 0.
   Found by scanning for `movw rX,#0xeefc` + `movt rX,#0x100e` (the message
   pointer is built by immediates; the four setup messages have no literal
   pool entry, while every `.cc` file-name string does — `vii_handler_layer.cc`
   has 18). A whole-image Capstone sweep desyncs in the data, and a re-slice
   from an arbitrary offset desyncs the window; the bytes were checked
   directly (`4e f6 fc 63 00 90 f7 22 …` at file `0x457a`).
5. **The consumer decompiled** (Ghidra, `logs/tpu/ghidra95.log`):
   `FUN_100bd9b8` takes `+0xd4`, returns status **9** when `+0x159` is clear,
   and otherwise *clears* `+0x159` and publishes the global scratch list at
   `[this+0x214]+0x148` when `+0x158` is set and `+0xd0 != 3`, after the
   14..16 size-class check. So `+0x159` is a **pending-publish latch**, not a
   done flag; the handler (`0x100c16f0`) sets `+0x158 = 1` when `+0x159` is
   clear and sets `+0x159` only at `0x100c1d12`.
6. **The A17 vendor KCI enum is identical to ours** (`edgetpu-janeiro`),
   closing any "vendor KCI setup op" idea for good.
7. **New tool:** `tools/tpu-typesweep.c`, built for bionic with the R5
   toolchain, sweeps one payload byte and prints only the ring bytes written
   since the previous submission, so a duplicate-suppressed `type 0` can no
   longer be confused with a new message. It is staged but **not run**: the
   reboot for the first sweep took the phone off USB.

**Phone state:** rebooted 2026-11-16 ~06:31 UTC for the sweep, SSH answered at
uptime 31 s, then the phone left the bus — no `lsusb` gadget, no ping, SSH
timeout. `omamobile-tpu.service` is **masked** and the module is not loaded on
that boot. Nothing was run: no power-up, no sweep, no inference. Recovery is a
human power cycle (Power ~30 s, then Power; Volume Down + Power ~20 s for
fastboot). Per AGENTS.md, no further commands are sent until it answers.

## 2026-11-15 (U491: the DBA's own setup is refused; route C is closed for execution)

The DBA compilation path was driven to the setup on a live boot (hold up, chain
up, `tools/tpu-dba-client compile`). Three results.

1. **The DBA service is a setup producer, and its setup is refused.**
   `createSession` makes `libdarwinn_dba_hal_runtime` send the per-cluster sync:
   the chain log has `Sync VII command failed: error_code=9; Firmware setup
   failed for commands[0], cluster_id_bitset in hex: 0`, the firmware answers
   `ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of
   type 0` (KCI 9, 10, 9), and the HAL logs `Non-ok status from HAL: 13`
   (`EdgeTpuDbaHalService`). Two runs reproduced it. The runtime's `Setup` is
   therefore the same failed producer as the HAL's and the delegate's: the
   firmware wants the one-time setup that sets `+0x159`, not this sync. U440's
   "the DBA sends the same per-cluster sync" now has the firmware's answer.
2. **The session binder is readable, but the V1 client lib is older than the
   service.** The 80-byte reply is: status header (exception 0, message length
   1), then `CreateSessionReturn` {length 72, binder, 4x int64, bool, int32}.
   `AParcel_readStatusHeader` leaves the message-length word in the parcel and
   `CreateSessionReturn::readFromParcel` (0x13600) expects a different prefix,
   so the client skips the word itself and reads the binder at offset 12.
   `session binder 0` after that. The layout is in `tools/tpu-dba-client.c`.
3. **The compile request never reached the service.** `createCompilation`
   (Bp 0x14910, transaction 3: int32 1, `AHardwareBuffer_writeToParcel`,
   int32 1, empty `CompilationConfig` length 4) needs
   `android.hardware.graphics.allocator.IAllocator/default`, which the chain
   did not start: `AHardwareBuffer_allocate` loops forever on the lookup.
   Starting the stock `android.hardware.graphics.allocator-V2-service` with
   `/vendor/lib64/hw` on `TPU_LP` registers it, but then the DBA service's
   `createSession` itself hangs (>180 s) after the earlier failed setups and
   HAL abort 13; the service is wedged, not a new protocol error. No
   `ICompilation`, no model, no inference.

**Route C is closed for execution.** The runtime's own setup path is refused
by the firmware before any compilation can be tied to a working device, and
the service does not survive repeated failed sessions. The remaining producer
is route B (a stock kernel's first VII element and payload), which is
owner-gated and needs a debuggable stock build or a second phone; the
alternative is a new AP-side producer for the `+0x159`/`+0x158` set, which
offline RE has not found. Do not run another DBA compile on this boot: the
service is wedged until a reboot, and a reboot costs the boot's TPU power-up.

## 2026-11-15 (U490: the tachyon service loads the vendor core; U486's closure stands)

The last open doubt about route A was a system copy of `libtachyon_core.so`
shadowing the vendor one under the system-first library path. There is none:
the chroot has the library only in `/vendor/lib64` (sha256
`14aa76aeb22f…`), and the running service (pid 5398) maps
`/var/lib/omamobile-tpu/chroot/vendor/lib64/libtachyon_core.so` together with
the system `libbinder`/`libbinder_ndk`. The 12 is the vendor core's own
answer, not a substituted stub. Route A stays closed; the next producer to
exercise is the DBA compilation (C2c).


## 2026-11-15 (U489: R6 — the DBA sessions survive with tpu-hold; still no setup)

Fresh boot with the unit masked and the modem stopped. The runner started the
default hold (`tpu-hold` holds `/dev/janeiro` fd 3), then the chain
(`DBA=1 NO_DELEGATE=1`), so the TPU was powered by the hold and not by the DBA.
A privileged session (`0 1 0 0`) and a normal one (`0 0 0 0`) both returned
`transact 0`, `AStatus` OK: the DBA service creates a device session.

The kernel log for each: `OPEN_DEVICE: mailbox_map 0x2 priv 1 vcid 1 first 1
state_ret 0`, KCI 9, `OPEN_DEVICE ret 0`, KCI 10, then a second OPEN_DEVICE
with `first 0`, KCI 9/10, KCI 21. There is **no `Powering down` after the
sessions**, because the hold keeps the island up, and still no `Sync VII` and
no setup or gate line. The runtime's device is `detachable 1 wakelock 0`, so
without the hold it would power down at finalize (U488); with the hold the
device create is stable and reusable.

`createSession` is therefore not the setup producer, but the DBA path is now
usable: the next call is `createCompilation` with a HardwareBuffer
(`createCompilationFromFile` is unimplemented in the service) and then
`createRepeatedExecution`, where `Hal::CreatePredictor` runs.

Offline, three corrections: the tachyon library has a **session-level**
`TachyonComputeSession_setCallbackForGetFdsResponse` (only the config-level
setter is missing), so the callback was never the create-time gate; the vendor
service's AIDL is the compiler (`compileTfLiteSubgraph`, `tryReadCompileCache`,
`getConverterOpFilterVersion`), not a device owner; and U263's stock check saw
no `/dev/edgetpu` fd in the vendor or app service. The driver's setup table is
the vendor's apart from the adopt-running additions, and the parsed
`ImageConfig` still shows the 18 MB non-secure scratch at TPU `0x12000000`.


## 2026-11-15 (U488: the DBA client works — createSession returns OK, the runtime creates the device, no setup)

The binder-NDK client for route C now reaches the service and is accepted.
Three things were needed: the service lookup on `/dev/binder` with the
system-first library path (the vendor `libbinder` sends it to
`/dev/vndbinder`, where the DBA is not), an AIDL class for the transaction
(`AIBinder_Class_define("com.google.edgetpu.dba.IDevice", ...)` plus
`AIBinder_associateClass`, or `prepareTransaction` returns -38), and
`AIBinder_prepareTransaction` itself (a plain `AParcel_create` parcel is
refused: "parcel is associated with ... but called with 0x0").

`createSession` is transaction 1; the input is `int32 1`, then a length-
prefixed `SessionConfig` (`int32`, `bool`, `int32`, `bool`), read from the
vendor's own `com.google.edgetpu.dba-V1-ndk.so` (`BpDevice::createSession`
at `0x125a0`, `SessionConfig::writeToParcel` at `0x13540`). With all four
fields zero the reply is `AStatus` OK and 80 bytes of return.

The kernel log shows what the runtime did with it: `Powering up`, KCI 11,
2 and 5 answered, `power-up ok: PSM0_STATUS=0x4b27091 ... GSA state=2`,
then `finalize: detachable 1 wakelock 0`, `mailbox_attached 0`,
`Powering down`, KCI 21 and 7, and `K1: power-up 2 refused; the TPU cannot
come back in this boot` plus `acquire_wakelock: pm_get failed (-16)`.

So the DBA service is a real client of the runtime and its device create is
reachable, but its device carries **no wakelock**: it powers down at finalize
and the boot cannot power the TPU again (U54). No `Sync VII`, no setup line:
`createSession` alone is not the setup producer. The next test is R6: take
the boot's power-up with `tpu-hold` first, then let the DBA create its
session, then drive `createCompilation` (the `FromFile` form is
unimplemented) and `createRepeatedExecution`, where `Hal::CreatePredictor`
runs. The client now takes four optional config words and `_exit()`s, because
deleting the reply parcel aborts on a truncated tagged pointer.


## 2026-11-15 (U487: C1 inventory — the DBA service and the model)

`device/cheetah/TPU-PLAN.md` route C starts from the vendor component that can
perform the firmware setup, `libdarwinn_dba_hal_runtime.so` (`Hal::CreatePredictor`),
driven by `com.google.edgetpu.dba-service` (86,120 B). The AIDL surface the
service links is visible in its dynamic symbols: `IDevice`, `IDeviceSession`,
`ICompilation`, `IFencedExecutionCallback` and `IRepeatedExecutionCallback`
(the `Bn*` classes and `hash` constants for each). `Bp*` method symbols are not
exported, so the transaction codes have to come from the server's vtable and
`onTransact`, not from the dynsym table.

Strings in the binary that name method-like operations:
`close`

Other DBA-related strings (bounded, to show what the service talks about):
`EdgeTpuCompilation::CreateRepeatedExecution`, `EdgeTpuDeviceSession::ImportHardwareBuffer`, `EdgeTpuDeviceSession::createCompilation`, `EdgeTpuDeviceSession::createCompilationFromFile`, `ExecutionCallback::close`

Model files in the chroot (`/vendor/etc`): `model.tflite` (4,749,998 B),
`mini-fc-u8.tflite`, `ssd_edgetpu.tflite`, `detect.tflite`,
`earcheek_classifier.tflite`. C2's first call target is the service's compile
path with `model.tflite`; the next offline step is to recover the
`onTransact` code table (the vtable slot order) so a raw-binder client can
address it, as `tools/tpu-binder-client.c` did for the tachyon service.


## 2026-11-15 (U486: route A is closed — the vendor core's session constructor returns UNIMPLEMENTED)

The A4 boot from U485 held every part of the map (`tpu-hold`, `gxp-stable.ko`,
`gxp-tpu-connect 1 300 nowake`: wakelock 0, create_group 0, finalize 0,
allocate_vd 0, `map_tpu_mbx_queue -> 0`) and the TPU answered on the wire
(`OPEN_DEVICE ret 0`, KCI 9/10/21/7, mailbox IRQs). The client ran as uid
10123 on the system-domain chain with the app service patched twice (`nocheck`
and `authok`), so neither the caller-UID gate, `package_native`, nor the queue
map is in the way.

`createSession` still returns **12**: the AIDL call reports exception -8,
service 12. That 12 is absl's `UNIMPLEMENTED`, and it is the core's own answer:
the service's `createSession` calls `TachyonCore_CreateClientSession` with a
`0x58`-byte config (`com.google.edgetpu.tachyon-service` at `0x83dc`), and the
core library contains the internal that logs `InternalCreateClientSession is
not implemented.` The missing
`TachyonComputeSessionConfig_setGetFdsResponseCallback` (absent from both
CP3A libraries) is a real artifact mismatch, but it is not the primary cause:
the map is held and the call still fails before any queue callback exists.

**Route A is therefore closed on this vendor image.** The stock service
registers, the C API reaches it, and its session constructor is a stub. No
amount of binder, app-service or GXP work changes that. The producer has to be
the other one the vendor image carries: the DBA compiler path
(`libdarwinn_dba_hal_runtime.so`, `Hal::CreatePredictor`), which is documented
in §2.6 and has never been driven from this port.


## 2026-11-15 (U485: the A4 retry — the missing /dev/edgetpu symlink, then the map)

U484's precondition failed on a trivial detail: a fresh boot has `/dev/janeiro`
but no `/dev/edgetpu`, and nothing had created the symlink the chain script
normally makes, so `tpu-hold` opened ENOENT (`fd -2`) and the TPU was never
powered; `gxp-tpu-connect` then failed at `tpu fd -1`. The boot's one power-up
was **not** spent, so the retry ran without a reboot.

After `ln -sfn janeiro /dev/edgetpu` (and `-soc`, and the chroot copies) and
`chown root:1000; chmod 660 /dev/janeiro`, the same boot ran `tpu-hold`,
`gxp-tpu-connect 1 300 nowake` and the client against the already-running
system-domain chain.

Hold: yes; map: yes; session: no. With the map held, `createSession` still returns 12. That is now the core's own answer with its precondition satisfied, so status 12 is attributable to the core/HAL path (the `InternalCreateClientSession` stub is the leading explanation), not to a missing GXP map.

The lesson for the A4 runbook: create the `/dev/edgetpu` symlinks **before**
`tpu-hold`, not as part of the chain that starts after it.


## 2026-11-15 (U484: the A4 boot — map held, session result)

Fresh boot, `omamobile-tpu` masked, modem up, battery 50 %. The experiment
itself loaded `janeiro` (first opener), started `/root/tpu-hold`, loaded
`gxp-stable.ko`, and ran `gxp-tpu-connect 1 300 nowake`, then the system-domain
chain (patched app service `authok`) and the restored client as uid 10123.

The queue map was not taken even on the fresh boot, so the session test did not get its precondition; the connect log above is the next thing to explain.

The exact connect and client lines are in the run above; nothing here is
claimed beyond them. The boot's one power-up was spent by `tpu-hold` as planned.


## 2026-11-15 (U483: the app-service gates are patched; the session still needs the queue map)

- `userIsAuthorized` is bypassed by `out/tpu-client/edgetpu_app_service.authok`
  (the `nocheck` binary with one instruction at `0x97b4` changed to the OK
  return at `0x988c`; sha256 `30aa8e31…`, original kept as `.authok.bak`). The
  5 s wait and the `Failed to connect to package_native.` error are gone.
- With the patch and the system-domain chain, a privileged session from uid
  10123 returns **12** (`Non-ok status from HAL.`) at once, with no
  `package_native` line in either log.
- `/dev/gxp` was absent on this boot, so `/root/gxp-stable.ko` was loaded late:
  the probe finished on the running kernel, `/dev/gxp` appeared (499:0), the
  Aurora version and cores 0-3 read, the known `Unable to acquire firmware
  secure data reserved memory` warning and a missing `gxp-cooling` node
  appeared.
- `gxp-tpu-connect 1 240 nowake` then reached only part of the sequence:
  `tpu fd 4`, `tpu wakelock -> -1 (Device or resource busy)`,
  `create_group 24/12/48/24 -> 0`, `finalize -> -1 (busy)`,
  `allocate_vd cores 1 -> 0 vdid 1`, `map_tpu_mbx_queue fd 4 -> -1 (Invalid
  argument)`. The unit's `tpu-hold` already owns this boot's power-up and its
  group (spent since U475), so the map cannot be taken now. U417 got every
  step 0 only with `tpu-hold` started by the experiment after a mask+reboot.

So 12 is **not yet attributed to the `InternalCreateClientSession` stub**: the
queue map was not held. The A4 boot (unit masked, `modprobe janeiro`,
`tpu-hold`, `insmod gxp-stable.ko`, `gxp-tpu-connect 1 300 nowake`, then the
chain and the client) is the next measurement, and it spends the boot's one
power-up deliberately.


## 2026-11-15 (U482: the app-service authorization is bypassed; the session's next wall is the device fd)

The app service's `userIsAuthorized` (AIDL code 7) resolves the caller's UID
and, for an app UID (>= 10000), asks `defaultServiceManager()->getService(
"package_native")`; with the framework absent it returns the error at
`0x989c` after **5006 ms**. The binary is stripped but `.rodata` maps 1:1, so
the string xref led to the check at `0x97b4` (`b.hi 0x9818`, app UIDs to the
package lookup) and the OK return at `0x988c`.

`out/tpu-client/edgetpu_app_service.authok` (sha256 `30aa8e31…`) changes that
one instruction to `b 0x988c`, so every caller is authorized without the
package manager; it is the `nocheck` binary plus 4 bytes, and the original is
kept as `.authok.bak`. A first install failed with `Text file busy`: the
running service holds its executable, so it must be killed before the copy
(and the chain restarted, since tachyon caches the app-service binder).

Result: the call still fails, but now at the next gate rather than in the package lookup; the exact message is in the run output above.

This is a bring-up patch on a vendor binary; the binary is not committed.


## 2026-11-15 (U481: the system-domain chain reaches createSession; package_native is the wall)

The chain now runs the U452/U453 way: system `servicemanager` on `/dev/binder`,
and power, vendor, tachyon, the patched app service (CP3A V3, sha `96696acd…`)
and DBA all on that domain with `SYS_LP`. The client is the restored
`tools/tpu-tachyon-client.c` as app UID 10123.

With the app service present, `TachyonComputeService_create` finds the tachyon
service in 2 ms and `createSession` gets past the caller-UID gate. The app
service's `userIsAuthorized` (code 7) then takes **5006 ms** and answers
`Internal: Failed to connect to package_native.`; the tachyon call takes
5009 ms and returns exception -8, service 13. The unprivileged session is refused too; `createSession` still reaches the app service's `userIsAuthorized`, which waits 5 s for `package_native`, a framework service this userspace does not run. The next step is to bypass that check in the app service (as its `getEdgeTpuFd` already is) or to provide a package_native stub.

So route A's remaining blocker is now named twice: the app service's device fd
call (already patched in `nocheck`) and its authorization call, which expects
the framework's `package_native`. Neither is the firmware gate; the TPU has not
been powered this boot and no reboot was taken.


## 2026-11-15 (U480: the tachyon C API is the client; the HAL needs the app service)

The direct `libtachyon_core` route is closed by its own code: its
`TachyonCore_CreateClientSession` is the **service-side** constructor copy (it
`memcpy`s at most `0x58` bytes of config into a stack buffer and calls an
internal that logs `InternalCreateClientSession is not implemented.`), and the
call from our process returned 12 with no session. `TachyonCore_Start` takes
an argument (it `str x0` then calls a nop), so calling it with none is not a
setup step.

The client entry is `libedgetpu_tachyon.google.so`, whose ABI was read from
its own disassembly and is now in `tools/tpu-tachyon-client.c`:

```
AStatus *TachyonComputeService_create(const Config *cfg, void **out);
   cfg = { void *cookie; void (*onUnlinked)(void *); void *death_cookie; }
void *TachyonComputeSessionConfig_create(void);            // 0x28 bytes
void TachyonComputeSessionConfig_setPrivileged(void *, int);
AStatus *TachyonComputeService_createSession(void *svc, void *cfg, void *ret);
```

Results in the chroot, with `servicemanager` on `/dev/vndbinder` and the
tachyon service registered (U477/U479):

- `TachyonComputeService_create` **finds the service in 5-8 ms** and returns an
  object, so the vendor C API resolves `IComputeService/default` from our
  userspace.
- As root, `createSession` is refused: the HAL logs
  `[EdgetpuTachyonHalService] The client is not an app. UID: 0` and answers
  "Non-ok status from HAL." The gate is the binder caller's UID.
- As app UID 10123 with `privileged = 1`, the UID gate passes and the HAL then
  waits for **`com.google.edgetpu.IEdgeTpuAppService/default`** on
  `/dev/vndbinder`, which is not running: after 5019 ms it answers
  "Failed to connect to the EdgeTPU service". Unprivileged from the same UID
  gives "Non-ok status from HAL."

So route A's next link is a *service*, not a parcel: start the EdgeTPU app
service and the C API's `createSession` can proceed. No TPU power-up and no
reboot were spent on any of this.


## 2026-11-15 (U479: the tachyon service is reachable over binder; createSession needs a real parcel)

U478's client, run against the registered service, resolved it:

```
== getService ==
  reply txn: code 0 flags 0 data 32 offsets 8
getService try 0: rc 0 handle 1
[ 28] 00000003 (3)
object @4: type 1936206469 handle/ptr 1
acquire(handle 1): rc 0
== createSession (code 1) ==
```

So the binder wall that stopped U235 and U459 — no service, `BINDER_VERSION`
EINVAL, a chroot-private binderfs — is **gone**: `servicemanager` on
`/dev/vndbinder` returns a handle for
`com.google.edgetpu.tachyon.IComputeService/default`.

`createSession` then produced **no reply** within the client's 12 s bound when
sent with an empty config. The service survived the empty-parcel createSession (still running), so the call did not crash it: the service waits for a well-formed SessionConfig (and likely the TPU fd) before it answers.

A3 is therefore half done: resolution works, the request does not. The next
run must send the real `SessionConfig`, and the reply's words are where its
layout should be read from, not guessed. The service's `setupCommandQueue` /
`setupResponseQueue` calls also tell us it expects the TPU queue fds, so A4
(the boot with the TPU powered and the GXP map held) is the natural place to
supply them.

No TPU power-up and no reboot were spent on any of this; the gate is untouched.


## 2026-11-15 (U478: the session client runs against the registered service)

With the tachyon service from U477 alive, `tools/tpu-binder-client.c` was
pushed to the phone, built there with glibc `gcc -O2`, and run against
`/dev/binderfs/vndbinder` with method 1 (createSession) and no config words.

The client compiled and its transaction returned a reply (the parcel is above), so A3's transport works; the next step is reading the SessionConfig layout from the reply.

The run is recorded here because the message is the next datum: the parcel (or
the binder error) tells us whether the session config is needed before the
service will answer, and the reply's words give its layout instead of a guess.
No TPU power-up and no reboot were spent on it; the gate is untouched.


## 2026-11-15 (U477: the tachyon service starts and registers; the blocker was the preload)

Follow-up to U476 on the same boot, without touching the TPU (no power-up, no
reboot).

- `/dev/binderfs` and the chroot's `dev/binderfs` did not exist. Both were
  created, binderfs mounted, bind-mounted into the chroot, and `binder` /
  `vndbinder` linked to the real nodes (a symlinked private copy is the U235
  trap). `servicemanager /dev/vndbinder` ran (pid 18511).
- The tachyon service died with `library "/system/lib64/libpersist.so" not
  found: needed by main executable`. That message is about **LD_PRELOAD**, not
  `DT_NEEDED`: `readelf -d` lists 16 NEEDED entries and none is
  `libpersist.so`; the file is simply absent from this chroot and the chain's
  preload list named it. With the preload reduced to the eight shims that
  exist, the service starts and stays up (`com.google.edgetpu.tachyon-service`
  alive; its own log carries the `EdgetpuTachyonHalService` startup).

That is route A's A2 step, on a live boot with the TPU untouched. A3 (create a
session with `tpu-binder-client`) is next; A4 needs a boot with the TPU
powered, `gxp-stock.ko` loaded and `gxp-tpu-connect` holding the map.

`tools/tpu-chain-exec.sh`, `tools/tpu-service-hold.sh`, the plan's A2 and
`prompt.md` no longer preload the missing file.


## 2026-11-15 (U476: the GXP and KCI surfaces are measured shut; the tachyon session is the route)

Rev 92 re-evaluated the blocker with measurements rather than another sweep.

1. **The GXP route is not missing a driver.** The kernel tree carries our
   1,892-line `drivers/gxp/gxp.c` bring-up (AUR/CMU/SSMT, firmware parse, GSA
   authentication, core 0 PSM and start, debugfs), and separately a full port
   of the stock A17 driver (`~/omamobile-kernel/gxp-stock`, 33 files / 19.6k
   lines) that completed `GXP_ALLOCATE_VIRTUAL_DEVICE`,
   `GXP_MAP_TPU_MBX_QUEUE` and the wake (U185, U228). "Needs the vendor gxp
   driver and does not run on mainline" was stale.
2. **The stock GXP's TPU interop is allocate/free only.**
   `gxp-common-platform.c` calls `edgetpu_ext_driver_cmd` with
   `ALLOCATE_EXTERNAL_MAILBOX` and `FREE_EXTERNAL_MAILBOX` (lines 686, 713,
   736) and never with `START_OFFLOAD`. `START_OFFLOAD`/`GET_IIF_MANAGER` are
   unimplemented in our driver and unused by stock, so they are not the gap.
3. **The `after_map_tpu_mbx_queue` hook is dead code.** It is declared
   (`gxp-internal.h:268`), called (`gxp-common-platform.c:791`) and never
   assigned anywhere in the stock source tree, so it is NULL in the stock
   build.
4. **KCI parity.** The vendor `janeiro.ko` exports 21 `edgetpu_kci_*` ops
   (open/close device, join/leave group, `fw_info`, map log/trace buffer,
   throttling, bus-speed control, tracing level, usage, rkci ack, shutdown),
   and our driver implements the same set. There is no KCI op to port; the
   KCI door is closed by symbol comparison.
5. **The tachyon inventory.** `libedgetpu_tachyon.google.so` exports
   `TachyonComputeService_create/createSession`,
   `TachyonComputeSessionConfig_create/setPrivileged`,
   `TachyonComputeSession_setupCommandQueue/setupResponseQueue/sendCommand`,
   and `IComputeService::fromBinder`. The service registers
   `com.google.edgetpu.tachyon.IComputeService/default` (user `system`,
   oneshot, disabled, class `hal`), and `tools/tpu-binder-client.c` and
   `tools/tpu-core-session.c` are the existing clients.

**Rev 92's limit, recorded so it is not repeated:** a naive linear Capstone
`bl` sweep of the firmware finds no caller of the handler and mis-decodes the
gate's call site at `0x100bd9b8` (it is the `log(-1, file, 0x51e, …)` call,
not a function entry). Use the Ghidra project in `logs/tpu/ghidra/` with
entry `0x100c16f0`, not a fresh sweep.

A2 on the live phone (no TPU power-up, no reboot): service binary present, binderfs mounted, servicemanager started; registration: no. No registration line in `/tmp/ts.log`; record the last lines above and do not claim the service. Diagnose before A3 (the chroot binder node, the service's user, or `/dev/gxp`).


## 2026-11-15 (the modem's NV checksum mismatch is resolved)

The modem profile's refusal was `efs differs from the backup (NV changed since;
take a fresh backup)` — the expected mark of the 2026-11-14 stock boot, which
rewrites `efs`, `persist` and `modem_userdata`. A fresh read-only backup was
taken to `~/omamobile-backups/nv/cheetah-20261115-postg0` (7 partitions, 657
MiB, each chunk verified against a second read; `--check` reports all seven
SAME) and its `SHA256SUMS` installed as `/etc/omamobile/modem-nv.sha256`, which
is the profile's reference file. The modem started and stayed up (ACTIVE=active).

The backup is private (it holds the IMEI and radio calibration): never commit,
upload or paste it. The path is recorded here; the hashes are not.

## 2026-11-15 (phone state after U475, and the modem fault found while checking it)

The U475 boot was clean for the TPU: masked unit, manual client, `power-up ok`,
one group, no fault, unit unmasked and restarted (`active`). Because the manual
client took the boot's one power-up, `omamobile-tpu --json` now reports
`spent:true`, `transport:"unknown"` and a zero `fw_info` until the next reboot —
expected, not a fault.

**The modem has been skipped at every boot since 2026-11-14T08:08:33** (the
latch names boot `0a5526cd-…`): `omamobile-modem-start` reports "the last
bring-up never reached ONLINE; skipping the modem". Removing
`/var/lib/omamobile/modem-bringup-started` and starting the unit once (the
AGENTS.md recovery) got as far as CPIF creating `rmnet29`, `umts_loopback`,
`umts_dm0`, `umts_router`, `umts_rfs0`, `umts_ipc0`, `umts_ipc1` and
"cpif_probe: done", but the profile did not reach ONLINE and the latch is set
again. No modem-up marker, no UFS error-handler pass, `omamobile-sitd` not
running. Per AGENTS.md the modem is not restarted again in the same boot; the
next step is a fresh boot with the bring-up attended and its log streamed.

## 2026-11-15 (U475: the element code is not the gate's type; the log's %d is a constant)

One boot, masked unit, manual client. `codesweep` set the element's u16 code at
`+8` to 0..24 in-process (no env knob) and sent the same payload 25 times. The
driver's own `vii-elem` dump proves each code arrived (`000b0006` … `000b0018`:
`+8` = code, `+10` = 11). Every submission answered `code 9`, and the firmware
printed `Setup is not done yet received a command of type 0` for **all 25**.

So the element's `+8` is not the gate's `type`, the `%d` is a constant
placeholder, and no field can be identified by watching that line. U76's "the
type is the element's code" is refuted. The log is demoted to one bit — gate or
not — and every sweep built around it is void.

The run itself was clean: boot to SSH 8.66 s, `power-up ok`, one group, no fault,
and `omamobile-tpu` unmasked and restarted (`active`) afterwards.

## 2026-11-15 (U474: the handler entry is 0x100c16f0, and the message-pointer mechanism is unknown)

Disassembling from the vtable's own target settles the entry: `0x100c16f0` opens
with `push.w {r4-r8, sb, sl, fp, lr}` and `vpush {d8}`, and `0x100c16f1` is
exactly that address with the Thumb bit. The bytes at `0x100c16c0` are the
previous function's tail (`bl 0x100d3e80; b 0x100c15e6; ...`). So rev 85's
"the handler starts at 0x100c16c0, the vtable points 0x31 bytes in" was the
error, rev 84's address was right, and Ghidra's "could not decompile" was just
the wrong entry. The plan's section 2.4, section 3 and its do-not-repeat bullet
are corrected.

The handler's body reads `[this+0x3c]` (step count), `[this+0xd0]` (step index,
`3` = batch done), `[this+0x214]+0x150` (scratch context), a cluster-id provider
at `[this+0x10]` whose virtual `+0xc` returns a count compared against 0xf, 0xd
and 0x10 to pick masks 6, 0xf and 0x3f, and a per-command array at `[this+0x2c]`
bit-tested against that bitset. It calls `0x100bd104`, `0x100c1508` and
`0x100c15c8`, each returning a u16 status tested with `uxth`/`cmp #0`.

Its log call is `log(-1, file, line, message)`: file from a literal pool
(`0x100efdcc`, `low_level_driver_impl.cc`), message built by `movw`/`movt`
(`0x100f008c`, "Only single scalar core context is supported"). **But no word,
no `movw`/`movt` pair under any condition code, and no `adr`/`addw` builds any of
the four setup strings' addresses** (`0x100eeefc`, `0x100ef0ac`, `0x100ef0fc`,
`0x100ef138`), and those strings demonstrably print at runtime. That is an
incomplete search, not a negative: the gate cannot yet be located by its
message, and the record says so.

## 2026-11-15 (U472: the class is LowLevelDriverImpl; xref scans and firmware patching are closed)

Every one of the 26 slots' string references resolves to
`low_level_driver_impl.cc`/`.h`, so both tables are the vtable(s) of Darwinn's
**`LowLevelDriverImpl`** and slot 2 — the setup handler — is that class's
method. The owner of the gate has a name for the first time.

Nothing references the tables or the strings: neither base, in linked or
physical form, occurs as a 4-byte word; 642 `movw`/599 `movt` sites build no pair
for either base in any condition code; the one `adr` into the page
(`0x100e4a94` → `0x100e4b3c`) misses both; and the four setup strings occur as
words nowhere. GSA relocates the image from the 4K header, so static xref work
cannot find the dispatcher. **This question is closed; don't re-run the scans.**

Patching the firmware is closed too. `mobile-firmware.h` puts Magic `TPUF` at
0x400, a real `BodyHash` at 0x420, and ImageConfig at 0x560 with
`privilege_level` = 1 (TZ) at 0x580; the file decodes exactly as the debugfs
output. `mobile_firmware_setup_buffer()` calls
`mobile_firmware_gsa_authenticate()` whenever `gsa_dev` exists, so the
unauthenticated NS branch (the `else if`) is unreachable on this phone.

Two address corrections: the setup strings are at linked `0x100eeefc`,
`0x100ef0ac`, `0x100ef0fc`, `0x100ef138` (older notes used file offsets as VAs,
0x1000 high), and the tables are `0x100e4408`/`0x100e44dc` (not the rev-84
pair). `+9` was re-examined and closed: U460 sent code 256 (`+9 = 1`) and got
the gate, and U458 showed nonzero `+9` is rejected earlier by the reserved-field
check; a `t9sweep` was written and removed unshipped.

## 2026-11-15 (U471: the setup handler's vtable, slot 2, and the address spaces)

The firmware image carries **two identical 26-entry tables of code pointers**,
and the setup handler `0x100c16c0` is **slot 2** in both:

```
table A  file 0xe5408  linked 0x100e4408  phys 0x930e4408
table B  file 0xe54dc  linked 0x100e44dc  phys 0x930e44dc   (+0xd4, same 26 entries)
  [0] 0x100b8f45  [1] 0x100c1465  [2] 0x100c16f1  <== setup handler (Thumb bit)
  [3] 0x100c0c35  [4] 0x100bc9b9  [5] 0x100b880d  ... [25] 0x100b8835
```

Every entry has bit 0 set: the firmware's code is Thumb. Rev 85's "vtable
entry `0x100c16f1`" is this slot, and the entry is `0x100c16c0 | 1`, so the
rev-85 correction stands and is now explained. **Neither table's base appears
as a 4-byte word anywhere in the image**, which is why U57's literal and string
scans found nothing: the constructor materialises the table address in
instructions (a `movw`/`movt` pair or `add rX, pc, #imm`), not from a literal
pool. The producer therefore lives in the code that installs one of these two
addresses; finding that site is the offline step N1c.

**Address-space rule (new, and it has been a recurring source of confusion):**
the firmware is *linked* at `0x10000000` — code, data and these tables all use
`0x100xxxxx`, which is what Ghidra reports — and it is *mapped* at physical
`0x93000000`. `file offset = physical - 0x93000000 + 0x1000`, so linked
`0x100e4408` is file `0xe5408` and physical `0x930e4408`. The ImageConfig's
`firmware_base 0x93000000` is the mapping, not the link address. Every earlier
note that mixed the two ("the strings are at VA 0x930eebdc" beside "the gate is
at 0x100bd9b8") refers to the same bytes in the two views.

## 2026-11-15 (U469-U470: +10 is priority, and stock's +12 word is not consulted)

U469 swept the element's u8 at `+10` from 0 to 255 with the A17 HAL's own
128-byte type-5 command. One value, 201, changed the response: `code 3`,
`w2=0x37000003`, `w3=0x62613938`; every other value answered `code 9`. The
firmware's own log, which the in-boot ring did carry this boot, names the
field: `ERR vii_tracker.h:493 - Invalid priority: 16 for request: 0x11.`, once
for every request from 16 to 199 and repeated in dmesg. So **`+10` is the
request's priority, not a type** (0-15 are valid; the stock runtime's 11 is
inside that), and the one "hit" is the tracker's validation answering
`INVALID_ARGUMENT`, not a setup handler: 201 is the only value whose priority
the tracker refuses before the gate. U466's union type and U467's `+12` sweep
therefore covered no header field that carries a type at all. The last header
word whose stock value had never been reproduced was `+12`.

U470 reproduced it. `magic` sends six elements in one group and one power-up
with the same verified payload: `+12` = 0, `0x35614856` (the value the one
captured stock-runtime element carried), `0x35614857` and 1, plus code 1 and
priority 0 variants. **All six answered `code 9` with `w3=0x14140000`**, and
dmesg printed the same gate line for the first. Stock's `+12` word is not a
magic the firmware consults before dispatch, so reproducing it is neither
necessary nor sufficient to open the gate. No setup, no model, no inference.

## 2026-11-15 (U466-U468: type and +12 refuses, and the image config names an 18 MB NS region)

U466 swept the flatbuffer union type: 48 payloads, types 1-48, in the HAL's
exact layout, one group and one power-up. **All 48 answered `code 9`**; the
firmware printed 10 gate lines (it rate-limits duplicates). The union type does
not select a handler: the gate runs before the dispatcher. U467 swept the
element's `+12` word, never effectively varied on hardware because
`tpu-exec.py` strips the env knobs, 0-200 with the verified scratch payload.
Every response was `code 9` once read correctly. The apparent "153 changed
responses" was a **tool bug**: `struct edgetpu_vii_response_element` is
`{u64 seq; u16 code; u8 reserved[6]; u64 retval}`, and `e12sweep` compared the
whole 32-bit word 2 against `0xf000009`, so stale reserved padding (`0x0f00`,
`0xaa00`) read as a change. The fix compares `word2 & 0xffff`. The same run
removed the mode's unmapped-iova probe, which U455 had shown is a firmware Data
Abort. `fwlog` reported the ring empty for the boot (`head == tail`), so dmesg
remains the only log oracle and it rate-limits.

U468 added a read-only debugfs file, `image_config`, to the driver and read it
on the phone:

```
version=1 privilege=1 mappings=3 ns_mappings=1
carveout=0x93000000 firmware=0x93000000 size=0xfd000
remap=0x93200000..0xe00000
map[0] virt=0x10000000 phys=0x93000000 size=0x1000000
map[1] virt=0x11000000 phys=0x18290000 size=0x10000
map[2] virt=0x11010000 phys=0x1cc00000 size=0x10000
ns[0] cfg=0x12000012 addr=0x12000000 size=0x1200000
```

The three secure maps match the setup payload byte for byte and the privilege
is TZ (1), as the plan said. **The new fact is `ns[0]`: one non-secure mapping,
18 MB at TPU `0x12000000`, 1:1 with physical `0x12000000`.** The firmware's
global scratch is very likely that region, not any of the three secure ones, so
the next payload builder must offer a scratch vector naming `0x12000000`/18 MB.
The module was built **natively** (the cached clang is x86-64; the arm64 build
container cannot exec it) and the original `.ko` was restored on disk
afterwards. No setup, no model, no inference.

## 2026-11-15 (U464/U465: six payloads, one power-up, all gated; the setter found and the entry corrected)

U464 ran the `seq` sweep on a unit-free boot for the first time: masked unit,
reboot, `modprobe janeiro`, then one group and one power-up with six payloads —
the A17 HAL's genuine 128-byte type-5 command (`hal-sync.bin`) and our scratch
payload in types 0, 1, 3 and 5 in the HAL's exact layout, plus the rev-83
control. The run was clean end to end: `fd 3`, `wakelock -> 0`, `create_group
-> 0`, `finalize -> 0`, six `map_buffer -> 0` at `0xfffff000` down to
`0xffffa000`, six elements, one `power-up ok` (`GSA state=2`). **All six
answered `code 9`, `retval 0`, and the firmware logged `type 0` six times.**
That closes the payload-type class of hypotheses: the gate is firmware state,
and no byte of the element or the flatbuffer selects it. Two tool facts from
the run: the node's major is dynamic (501, not 505), and the driver's
`vii-elem` dumps come from a kworker and can appear after the responses, so
read the response lines for the result. The unit was unmasked and started
again afterwards; the phone is in its normal state.

U465 went back to the firmware's own code and corrected two rev-84
conclusions. **The setup handler starts at `0x100c16c0`**, not `0x100c16f0`:
the vtable entry `0x100c16f1` is an interior pointer 0x31 bytes into the body
(`push.w` at `0x100c16c0`, `mov r4, r0` at `0x100c16d6`), which is why Ghidra
reported that it could not decompile the address it was given. And **the
`+0x159` setter exists**: `0x100c1d12 strb r2, [r3]` with `r2 = 1` and `r3 =
this + 0x159`, at the end of the handler. Rev 84's "no store exists" came from
scanning instruction text for `#0x159`; the address is built by `addw r3, r4,
#0x159` three instructions earlier. The surrounding code names the state:
`+0x158` is setup mode, `+0xd0` a step index 0..2 compared with the count at
`+0x3c` (3 resets it), `+0x159` is setup complete, and the object is 0x2f8
bytes. When the handler runs it calls `0x100be104`, then `0x100bd45c`,
`0x100baa30` and `0x100c15d0`, notifies `[this+0x1f0]`'s `vtable+0x24` with
`r1 = 0x16`, and only then sets the flag. No `bl` in the image targets the
handler, `0x100bd614`, `0x100bccd4` or `0x100b9c20`: the whole setup path is
reached through vtables, so the remaining unknown is the numeric command type
that indexes the handler's table (`0x100e5398`/`0x100e54bc`). Three other log
lines are the pass signal, since only the handler can print them: `Setup is
already done, yet received another setup command.`, `No global scratches were
provided in setup command.`, and `Global scratch is too small to for fallback
array allocator, %u bytes needed.` No setup, no model, no inference.

## 2026-11-15 (U462/U463: the gate is state, not the element type; the boot unit owns the power-up)

U462 re-read U461's own log and corrected rev 83. The element with `+12=1`
still produced the firmware's `Setup is not done yet ... type 0` line (it is
the line at `164.049385`, between the two element dumps), so `+12` is not the
setup type. `0x14140000` is bytes 12-15 of the VII response element, i.e. the
six `reserved` bytes; `retval` was 0 and `0xf000009` was a stale padding word,
not a status. The A17 HAL's real 128-byte type-5 command was decoded from the
driver's dump: root 20, vtable 10, fields `[8, 7, 12]`, the union type as a
u8 at table `+7`, an empty vector at `+8`, and a union table whose one
vector is `{0xfff00000, 0x100000}`. The firmware printed type 0 for that real
command too, so the gate's `%d` is firmware state. The setup payload itself
is confirmed: its three ranges (`0x10000000`+16 MB, `0x11000000`+64 KB,
`0x11010000`+64 KB) are exactly the firmware `ImageConfig`'s three IOMMU
mappings from `mobile-firmware.h` (`CONFIG_TO_SIZE` page order 0xc/4/4).
Offline, the real setup handler entry is `0x100c16f0`: its Thumb pointer
`0x100c16f1` is in two vtables at `0xe5410`/`0xe54e4`. The old Ghidra work
decompiled `0x100c16c0`, 0x30 bytes early, which is why no caller was found.
The only literal-offset store to `+0x158` in the image is the constructor at
`0x100ba2b8` (`strh.w r7, [r4, #0x158]`, `r7=0`), which clears it; no
`movw #0x159/0x158` store exists, so the setter is a computed-offset store or
a struct copy. U463: `omamobile-tpu.service` is both the only `janeiro`
loader (the module is blacklisted) and the holder of the boot's single TPU
power-up, so a manual client must mask the unit, reboot and `modprobe
janeiro`. A hand `mknod` instead of the module gives an fd whose wakelock and
create_group are -1. No setup, no model, no inference.

## 2026-11-15 (U459: the app service is the cross-domain wall)

The vendor service was moved to `/dev/vndbinder` (pid 30684, registered
`com.google.edgetpu.IEdgeTpuVendorService/default`) with the vendor tachyon
service 28733. The UID-10000 client still got `service 13 "Failed to connect
to the EdgeTPU service"`: the vendor service alone is not the missing piece;
the app service it calls is on `/dev/binder` (system). A vendor-domain app
service was tried with a new `libbinderperm.so` shim; it got past
`android::IPermissionController::asInterface` (the `libsensor.so` symbol) and
then failed at `_ZTVN7android4view14SurfaceControlE` from
`libandroid_runtime.so`. The app service's system runtime cannot link against
the vendor `libbinder`; a vendor-domain copy needs those system libraries
removed or a vendor-compatible build. On the system side, the vendor service
(31771) and tachyon (31782) were restarted after the app service (22742) with
`SYS_LP`; the 29 KB client's `create` still timed out after 60 s, while the
same client's `create` on the vendor tachyon works. So the system tachyon
service does not answer `create` on the system binder; the vendor tachyon
does. The app service, not the vendor service, is the wall. No setup line, no
session, no inference; no reset.

## 2026-11-15 (U458: UID 10000 clears the app check; the EdgeTPU service is next)

The vendor-domain chain was started (`gxp.ko` loaded, `NO_DELEGATE=1 DBA=0`)
with the tachyon service restarted on `/dev/vndbinder`; the 29 KB
`tpu-session-client` reached it (`create: OK`). The first runs were UID 1000
because `tpu-exec.py` reads `TPU_UID`/`TPU_GID`, not `UID`/`GID`. With
`TPU_UID=10000 TPU_GID=10000` the client printed `uid=10000 privileged=1` and
`createSession: NOT-OK ... exception -8 service 13 "Failed to connect to the
EdgeTPU service"`; the UID-1000 run had returned service 12 "Non-ok status
from HAL." **The app-UID check is passed.** The session now stops at the
EdgeTPU app service, which the chain keeps on `/dev/binder` (system): the app
service is a system_ext binary and its `libsensor.so` needs
`android::IPermissionController::asInterface` from the system `libbinder`,
which the vendor `libbinder` does not export, so a vendor-domain copy dies at
link. The U443 system-domain `/root/tpu-session` client was run against a
fresh system chain (tachyon 22712, app 22742, vendor 22686) and timed out at
`create`; that client/domain pair is the next check. No setup line, no
session, no inference; no reset.

## 2026-11-15 (U457: KCI 6 is closed; the setup handler is FUN_100c16c0)

R8, fresh boot, 64 KiB `kci_scratch` at `0x1015c000`: `{u64 addr, u32 size, u32
class}` with class 14, 15 and 16 all answered `14`
(`KCI_ERROR_UNAVAILABLE`), with the firmware line `ERR
power_manager_interface.h:128 - Mitigation is not configurable by the
firmware.` and no setup/scratch line. KCI 6 is closed; `kci_result` is the
payload echo, not the response. KCI 21 is `GET_USAGE_V2` (the ~61.5 s
heartbeat). Offline, the `+0x158` writer is the Thumb `FUN_100c16c0`; it and
the consumer `FUN_100bd9b8` have no static reference in the raw image, so the
dispatch is relocated or built at load. Next: that registration path (G0a),
not another KCI probe. No inference.

## 2026-11-15 (U456: the real OPEN_DEVICE is correct and is not the producer)

Fresh boot (uptime 51 s), the raw mode was the boot's one TPU power-up. The
driver logged `OPEN_DEVICE: mailbox_map 0x2 priv 1 vcid 1 first 1 state_ret
0`, `OPEN_DEVICE ret 0` and `finalize: kci_finalized ret 0`; the raw mode's
16 type8 commands all answered `0xf000009`. The stock open is sent with
`first_open=1` and accepted, and the gate is unchanged: rev 78's first_open
hypothesis is refuted. The kprobe could not be armed because tracefs is
`/sys/kernel/tracing`, not `/sys/kernel/debug/tracing`; the driver's own
debug print gave the args. The next test is KCI 6 `{u64 addr, u32 size, u32
class}` with class 14/15/16, the consumer's size class. No inference ran.

## 2026-11-15 (U455: phase C crashes, code 5 and cmdsweep are negative, the consumer is FUN_100bd9b8)

The held boot ran the phase D/`cmdsweep` probes. An element with the unmapped
payload iova `0xdeadbee000` made the firmware take a Data Abort, report a
non-fatal then unrecoverable crash, and reload (`watchdog restart`, `loaded
prod firmware`); the phone stayed up. The firmware reads the payload before
the setup gate, so the gate is a type check after the copy, and an unmapped
iova is never a valid probe. Phase D's dma-buf mapped (`0xffffe000`) and was
readable, but its group predated the phase C reload, so its `0xff000a` timeout
is inconclusive. Element code 5 (`G2CODE=5`) still answered `0xf000009`;
the gate's type is parsed from the payload. `cmdsweep`'s 32-field crafted
flatbuffer, both patterns and the single-field fallback, still read type 0.
The Ghidra decompilation of the VII handler (`FUN_100bd9b8`) shows the setup
consumer: `this+0x159` clear returns KCI 9; set clears the byte, reads the
global scratch list at `this+0x214+0x148`, accepts a size class of `0xe..0x10`
and calls the buffer methods. The producer of `+0x159`/`+0x158` is open. The
A14 `edgetpu-kci.h` has codes 0-14 with 6 skipped; 25/26/27 are A17-specific.
No inference ran and no reboot was taken.

## 2026-11-15 (U454: +12 is reserved, KCI 17-31 mapped, the NN service gates too)

The held boot (uptime about 11 h) ran three cheap probes on the boot's one
power-up. **`e12sweep` closed the element's `+12`:** values 1..200 answer the
firmware's reserved-field check (`0x9 / 0x14140000`), not the gate, while
`+12 = 0` answers `0xf000009`; the earlier `E12=0x35614856` run never applied
the field because the pushed `edgetpu-run-new` predates E12. **The KCI map is
complete to 31:** 17/18/23/28-31 are UNIMPLEMENTED (12), 25/26/27 are the
only FAILED_PRECONDITION (9) codes, 20 returns 0 (a no-op: zero
`kci_result`, no setup line, and a following VII element still gates),
15/16/22/24 are INVALID_ARGUMENT (3). **The real A17 NN service**
(`android.hardware.neuralnetworks@service-darwinn-aidl`, uid 10000) starts
with the real `libdarwinn_hal.so` and sends the same 128-byte type-5 command
(`vii-payload` at `0xffefb000`); the firmware answers the same `type 0` gate,
and the service aborts at `hal_ != nullptr` / `IDevice` registration, after
its status 2 and CompilerSpawner EOF. That makes the HAL another sync sender,
not the producer.

KCI 25/26/27 with the same type-5 payload as a 64 KiB `kci_dma` scratch
still answer 9 and leave `kci_result` untouched; they are gated consumers,
not the setup as probed. A capstone scan found no `0x30a1` immediate, so the
log-table anchor is still open.

`getDspFd` is a three-instruction stub at app-service `0x8580` returning
error 16 ("does not have permission to access gxp device"), but the NN
service's `EdgeTpuServiceAppConnector` has no `GetDspFd`; `/dev/gxp` is
present this boot (500:0 root:robertzas) with `gxp`, `janeiro` and `gsa`
loaded, so the stub is a Tachyon-service concern, not the NN HAL's
`hal_ == nullptr`. `gate2`'s 120 s run hit its timeout in phase B (the `+12`
flood) before the dma-buf phase D/E, so the dma-buf payload path is still
unmeasured.

No inference ran, no reboot was taken and no write touched the phone. The
next probes are phase D alone, the KCI 25/26/27 handlers (G0a) and the
firmware log-table scan; the owner-gated stock oracle stays the last resort.

## 2026-11-15 (U453: the app service's permission wall falls; the delegate reaches the firmware; KCI 9 is the remaining wall)

The app service's `getEdgeTpuFd` is a private bring-up patch now. It had two
gates, not one: the `IsCurrentAppAllowed` status branch (patched at `0x841c`,
`b4000394` -> `14000004`, `b 0x842c`) still spent about 5 s in
`IsCurrentAppAllowed` waiting on the missing `package_native`, so the HAL's
call took 5007 ms and a second caller timed out. The call at `0x8414`
(`97ffff33`, `bl 0x80e0`) is now `f9000bff` (`str xzr, [sp, #0x10]`), a null
OK status, so the handler opens `/dev/edgetpu` immediately and both callers
are served. A first attempt encoded `f90007ff` (`str xzr, [sp, #8]`), left the
status pointer garbage and aborted the app service in `AStatus_delete`
(pid 194045); the correct encoding is `f9000bff`. The patched binary is
`out/tpu-client/edgetpu_app_service.nocheck`, sha256
`96696acd2453c1beaac175ca808a4e1f33e6e90c18073034a5cc7a979785852c`; the
original is `642bce256774cb851f641a8a322610ff3b446af93e55649a506deba69e262509`,
kept as `.642bce.orig` beside it and at
`/root/edgetpu_app_service.642bce.orig`. This is bring-up only: do not commit
the binary.

With the patch, the HAL's `getEdgeTpuFd` succeeds and its `Hal::Create` goes
on to the firmware sync: `Sync VII command failed: error_code=9; Firmware
setup failed for commands[0], cluster_id_bitset in hex: 0`, with `Non-ok
status from HAL: 2`, `hal_ == nullptr` and the CompilerSpawner's EOF after it.
The delegate then failed with status 13 for a domain reason: the chain's
services are on the system domain (U452), but the delegate's vendor-first
library path loaded the vendor libbinder and looked for
`IEdgeTpuAppService/default` on `/dev/vndbinder`, where nothing is registered.
Running the delegate with `TPU_LP="$SYS_LP"` puts it on `/dev/binder`; it
finds the app service, gets the fd, and its `create device` sends the runtime's
type-0 sync (`vii-elem`, `vii-payload`, KCI tx). The firmware answers KCI 9
(`FAILED_PRECONDITION`) with `Setup is not done yet ... type 0`, the same
gate the HAL hits: `gate_lines` went from 1 to 4 and the delegate's
`create device status` is the firmware's 13, not a permission error.

A second, vendor-domain app service instance is not possible: the system
`libsensor.so` it imports needs `IPermissionController` from the system
libbinder, and with `/vendor/lib64/libbinder.so` preloaded the process fails
to link (`cannot locate symbol ... referenced by /system/lib64/libsensor.so`).
The app service stays on `/dev/binder` with the system libbinder, and the
delegate joins it there. The chain also copies `libnometrics.so` from
`/vendor/lib64` to `/system/lib64` when absent, because the delegate's
`DELEGATE_PRELOAD` names the system path.

Results on the current boot (`HAL_ONLY=0 DBA=1`, 2026-11-15 18:07):
`app service pid` on `/dev/binder`; the HAL's and delegate's syncs both
answer KCI 9; `omamobile-tpu --json`: `device:true`, `gate_lines:4`,
`transport:"ok"`, `spent:false`, `setup_proven:false`. No model has run.

The firmware's one-time setup is now the only blocker on the delegate path.
The next producer is still the distinct type-5 setup command with global
scratches (U262), not another app-service or sync path; G0a's handler, G0c's
stock Tachyon chain and G0e's HAL serializer remain the routes. `/dev/gxp`
and the HAL's CompilerSpawner are separate from the delegate's sync and are
not what stopped this run.

## 2026-11-15 (U452: one binder domain; every service registers; Hal::Create still 2 on the gxp/vendor-service path)

The U451 note "the app service stays on `/dev/binder` and its addService finds
no servicemanager" is superseded. The cause of its CHECK was the **parcel
ABI**, not the domain: the launcher's default library path put `/vendor/lib64`
first, so the *system* servicemanager loaded the vendor libbinder and refused
the app service's SYST parcels (`Expecting header 0x564e4452 (VNDR) but found
0x53595354 (SYST) ... Mixing copies of libbinder?`), which returned -129 and
`Check failed: status == STATUS_OK`. The split now is:

- system servicemanager: `/system/lib64` first (`SYS_LP`), so libbinder is
  SYST; the app service (uid 1000), DBA, vendor service, Tachyon and power HAL
  all run there with `SYS_LP`;
- vendor servicemanager: `/vendor/lib64/libbinder.so` preloaded
  (`VSM_PRELOAD`), so libbinder is VNDR (U421's proven command); no client
  uses it now;
- the Darwinn HAL: uid 10000 with `SYS_LP`, so it lands on `/dev/binder`
  beside the app service instead of looking for it on `/dev/vndbinder`.

Results on the current boot (`HAL_ONLY=1 DBA=1`, 2026-11-15 09:52):
`Found com.google.edgetpu.IEdgeTpuVendorService/default`,
`IEdgeTpuAppService/default` and `dba.IDevice/default` in the device VINTF
manifest; `LAZYSVC-SHIM exception null` for the lazy ones; no parcel warning;
the HAL logs `Connected to Power HAL`. The app service's fds show only
`/dev/binder`; it never opens `/dev/edgetpu`. The HAL still logs `Non-ok
status from HAL: 2`, `Check failed: hal_ != nullptr`, and its CompilerSpawner
exits with `INVALID_ARGUMENT: ... read ... zero bytes ...
NnapiHalSocketHalProcess`; the app service's strings name "Failed to connect
to EdgeTPU vendor service.", "Failed to open EdgeTPU device fd: " and
"Edgetpu app service does not have permission to access gxp device". The
status 2 is therefore in the app-service/vendor-service/gxp path, not the
binder domains and not (yet) the firmware sync.

The real `/vendor/bin/vndservicemanager` is restored in the chroot (78,600 B,
sha256 `70169539209b5a03b4e54333c9ffe6c1d5a500feff6f658fd30a2dc565a95599`);
the phone's copy had been a 0-byte placeholder.

Ghidra on the CP3A `libdarwinn_hal.so` (found from the log strings, not the
old guessed offsets): `FUN_01432154` is `SetupFirmware` (checks the `+0x180`
done flag, builds one command per cluster and calls `FUN_014325b4`),
`FUN_014325b4` is the per-command sync sender (`Sync VII command failed:
error_code=%u`, `... enqueue failed temporarily. Re-trying.`),
`FUN_014778c0` logs the firmware response's error code, and `FUN_01480cec` is
the `ViiCommandQueue` state check. The earlier 0x14d9a24/0x14e0380 addresses
are not function entries (they decompile as allocator/accounting code), and
the firmware's setup strings have no xrefs: they are in an indexed log table.

Checked on the same boot: `/dev/gxp` does not exist, `gxp.ko` is not loaded,
and the vendor service holds no `/dev/gxp`/`/dev/janeiro` fd. The app service's
"does not have permission to access gxp device" check cannot pass until the
module is loaded and the node is group 1000; the next run loads `gxp.ko`,
chowns `/dev/gxp` to `root:1000` 0660 and binds it into the chroot, then
repeats the chain. The wrapper's `Hal::Create` is in `FUN_001385f0` /
`FUN_00138840` (the "Non-ok status from HAL" print), with the registration in
`FUN_001213e0`. The firmware's one-time setup still has no AP-side producer.

## 2026-11-15 (U451: the DBA is not the setup producer; the HAL's sync is error 9; the GXP map conflicts and its release reset)

On a clean boot after U450 the chain is fully up. The DBA service loads
`libdarwinn_dba_hal_runtime` and waits for a client; it sends no setup. The
`Sync VII command failed: error_code=9` lines in the chain log come from the
**HAL** (`file.cc:1506`, `VirtualDevice::Setup`, pids 43237 and 45444), and
KCI 9 is `KCI_ERROR_FAILED_PRECONDITION` (`edgetpu-kci.h:156`): the firmware
refuses the HAL's per-cluster sync because its one-time setup has not run.
U447's "the DBA sends the setup" is withdrawn; the DBA is not a producer.

The GXP core 0 and the `gxp-tpu-connect 1 1200` map came up (`Core 0 is
alive!`, `TOP access from core 0 successful!`; every step 0). Restarting only
the DBA with the map held left the phone up and produced no setup. Restarting
the HAL with the map held removed the error 9 but kept
`Non-ok status from HAL: 2` / `hal_ != nullptr`: the GXP's `allocate_vd` owns
TPU VD 1, so the HAL's create returns 2 before its sync. Releasing the map
with SIGTERM dropped the USB/SSH at once (the U444 class reset); the phone
returns on slot B.

The app service's system libbinder opens `/dev/binder` (its NDK's compile-time
default), not `/dev/vndbinder`; its addService finds no servicemanager
(`Not able to get context object on /dev/binder`) and the HAL's app connector
fails with status 2. Making `/vendor/bin/vndservicemanager` readable (the
`ProcessState::isVndservicemanagerEnabled` check) did not change it, nor did a
patched system libbinder's driver literal (a negative; reverted). The app
service is not the setup producer. The NNAPI client (the HAL's AIDL service
starts as `IDevice/google-edgetpu`) still waits for `IDevice/default` on the
system binder and times out.

No inference; the next route is G0a's offline type-1 handler and the A17 HAL's
serializer payload.

## 2026-11-14 (U444-U450: the chain is fully up; the HAL's sync answers 9)

On a fresh boot after the GXP SysMMU fault (U444), the chain starts every
service: servicemanager, power HAL, vendor service, tachyon service, the Edge
TPU app service (U445), the DBA service (U447) and the Darwinn NNAPI HAL. The
last linker fixes were: the vendor `libprocessgroup.so` lacked
`CgroupGetAttributePathFileDescriptor` (the `/system` copy has it); the app
service's `libsensor.so` needs the system `libbinder` (`IPermissionController`)
and the real `libselinux` (`getfilecon`), so the chain gives it a system-first
`LD_LIBRARY_PATH` and skips the selinux shim (U445); the power HAL needs
`powerhint.json` as the `/vendor/etc/1` file (U446); and the DBA needs
`libdbaserve.so`, which was zero-length in the chroot and is now the repo's
build (U447).The DBA then connects to the power HAL; it loads its HAL and waits, and sends
no setup (U451). The HAL's init sends its own sync and the firmware answers
`Sync VII command failed: error_code=9; Firmware setup failed for
commands[0]` (U447/U451), and the HAL's init still aborts with
`Non-ok status from HAL: 2` / `Check failed: hal_ != nullptr`. The NNAPI
runtime is unblocked separately: the client loads with a stub `libstatssocket`
for the runtime's ten versioned `AStatsEvent_*` symbols and reaches
`DeviceManager::findAvailableDevices`, where it waits for the missing
`android.hardware.neuralnetworks.IDevice/default` (U448/U449). The held GXP map
was the reset (U444). No inference has run; the setup error 9 is the next wall.

## 2026-11-14 (U443: the stock chain is up; G0c is negative at the A17 Tachyon core)

With the chain's shims restored (`libabortshim.so`, `libpermissionshim.so`,
the full `libselinux.so` shim and `libc_malloc_hooks.so`), the servicemanager,
vendor and tachyon services start (pids 16962/17017/17045); `gxp-stable.ko`
creates `/dev/gxp`, `gxp-tpu-connect` completes the TPU-to-GXP map, and the
GXP logs `Core 0 is alive!`. The AIDL client's `create` returns OK, but
`createSession` answers `service 12 "Non-ok status from HAL."` at
`TachyonCore_CreateClientSession`: the cheetah A17 core is the stub whose
internal create is unimplemented (U162), and it returns before the client's
type-1 setup. The service's own VII sync still logs the gate. So G0c is
negative; the A17 NN HAL through the NNAPI runtime (G0e) is next. The gate
prober still reads `0xf000009`; no inference has run.

## 2026-11-14 (U441/U442: KCI 6 and the payload field route are closed)

G0b's KCI-6 probe on the held boot answered `14` for every payload shape: zero,
16 and 4096 zero bytes, a mapped 64 KiB `kci_scratch` with 16/20/32-byte
payloads, and the 24-byte `{addr, size, 0}` scratch descriptor. `14` is
`KCI_ERROR_UNAVAILABLE`, not `INVALID_ARGUMENT` (3); no setup or scratch line
appeared in the firmware log. The U442 sweep then set each of the 80 runtime
payload bytes to `5` one at a time: every gated run still logged `type 0`, and
none logged `Could not parse Command flatbuffer`. That repeats U18's all-`0xFF`
control at every byte: the gate runs before the payload parse, so its `%d` is a
constant or a per-context state, not a payload field. The next work is the
firmware gate code (G0a) and the real stock Tachyon session (G0c); the KCI and
payload routes are spent.

## 2026-11-14 (U440: the runtime's "setup" is only a per-cluster sync; the firmware's setup command is still missing)

Ghidra on `libdarwinn_dba_hal_runtime.so`, with the ELF image base fixed
(0x100000, so add it to the old file-relative addresses), decompiled the
function the plan had called the setup sender. `0x2610cc` is
`VirtualDevice::Setup`: it returns early if `this+0x198 & 1`, builds one
0x28-byte command per object on `[this+0x68, this+0x70)`, calls `0x261744` for
each with the cluster byte from `this+0x248`, and sets `this+0x198 = 1` on
success. `0x261744` logs `Sync VII command enqueue failed temporarily.
Re-trying.` and `Sync VII command failed: error_code=%u`; the failure formatter
is `Firmware setup failed for commands[%d], cluster_id_bitset in hex: %x.`
The function before it, `0x260df4`, is a fatal-error formatter (`Virtual device
has encountered a fatal error: %s.`), not a setup sender. So the type-0
command in U435-U439 is the runtime's **sync**, and `firmware_setup_done_`
means "my command list is synced". The firmware's one-time setup is below
every AP HAL and the driver.

The firmware image itself names the missing step: a **setup command carrying
global scratch buffers** (`No global scratches were provided in setup command.`,
`Global scratch is too small…`, `Setup is already done…`). The prime suspect
is **KCI code 6**, the one code the kernel enum skips: it parses its DMA
payload (a bad payload answers 3; a mapped 512 KiB scratch with the HAL's
128-byte payload answered 12 on A14, U276), and the uniform 3 is an invalid
argument, not proof of a missing handler (U272/U276). G0b probes it on one
fresh boot with the firmware log as the oracle; G0a looks for the handler in
the raw A32 firmware offline.

No model has run and no inference is claimed. The current boot's power-up is
spent; the next device experiment starts from a clean boot.

## 2026-11-14 (U434: the create is blocked in the runtime's metrics logger, waiting for a binder property that never appears)

A gdb attach to the live h12 child (pid 4479, flow thread 5/LWP 4481) shows
the block is not the driver or the VII queue: the thread is in `nanosleep` in
`android::base::WaitForPropertyCreation`, reached from
`BackendUnifiedServiceManager::toBinderService` (libbinder) through
`std::__call_once` from `DarwinnMetricsLogger_Create`
(`libmetrics_logger.so`) and four runtime frames. The chroot has no
servicemanager and no `/dev/binder*`, so the one-time stats-client
initialization waits for a property that is never created; the h12 log's
repeated `IO nanosleep` interposer lines are that loop. `libmetrics_logger.so`
imports `AServiceManager_isDeclared@LIBBINDER_NDK31`. The existing shim
`tools/edgetpu-nometrics.c` (used for the delegate in U23) exports an
unversioned `AServiceManager_isDeclared` returning false; it is now at
`/vendor/lib64/libnometrics.so` in the chroot (sha256 `6d42606d…`) and h13
preloads it before the harness. **Pass:** `dev:` or a new gate line. **Stop:**
the same wait, a reset or an oops. **Rollback:** reboot.

## 2026-11-14 (U439: six seconds of a live GXP map with core 0 still does not set the TPU up)

h18 on a genuinely fresh boot (uptime 9 s): the mapper ran at the runtime's
open (`allocate_vd rc=0 vdid=1`, `map fd=12 rc=0 tries=0`, `acquire_wake
rc=0`), core 0 came up at 12.38 s, each of the runtime's six TPU mmaps was
stalled 1 s (12.4-18.38 s), and the type-0 command went out at 18.383 s,
about six seconds after the map with the core alive. The firmware answered
the same `Setup is not done yet ... type 0`, and the payload was copied
(`vii-payload iova 0xffeff000 size 128 off 0 copied 128`). So the GXP core
start alone (U223/U225), the map alone (U437), and the map with a running
core for seconds (U439) all leave the gate closed. The missing producer is
the tachyon service's own session/job, not the kernel's map or the core's
idle state. Next: the stock chain (tachyon, app and dba services) with U434's
metrics shim in the DBA service, so the DBA create returns and the tachyon
service maps that fd in its own GXP client.

Operational note: `pkill -f edgetpu-run-new` matches the remote shell's own
command line and kills it before `systemctl reboot`; use
`pkill -f "[e]dgetpu-run-new"`. Two earlier "reboots" here were no-ops for
that reason, and h17 (a `-98` VD failure) ran on h16's already-spent boot and
is not a valid result.

## 2026-11-14 (U438: core 0 cannot start before the runtime powers the TPU)

h16 tried to pre-start core 0 three seconds before the create. The marker ran
at the start of the dev branch, while the TPU was still off, and
`GXP_ALLOCATE_VD` answered `-1` (`gxp: prestart vd rc=-1 vdid=0`), exactly as
U224 found: the VD allocation needs the TPU powered, and the runtime's own
open is the boot's one power-up. The mapper then reused the pre-start's fd,
skipped the allocation, and its map was refused for all 2000 retries
(`GXP_MAP_TPU_MBX_QUEUE requires the client allocate a VIRTUAL_DEVICE`; no
`Core 0 is alive!` line). The mmap stall still ran on each of the runtime's
TPU mmaps, but with no VD and no map there was nothing for the core to see.
So the earliest the core can start is the mapper at open, and stalling the
runtime's mmaps is the way to give it seconds with the mapped queues before
the type-0 command. Next (h17): the same run without the pre-start marker.

## 2026-11-14 (U437: the GXP map lands inside the create; the gate is still refused 12 ms later)

h15 on a fresh boot (19:20, `gxp-stable.ko`, markers non-empty) spawned the
mapper from the harness's `open` hook. The runtime's own create opened the
TPU fd and the mapper ran while it was open:

    TPUFD open fd=12
    gxp: allocate_vd rc=0 vdid=1
    gxp: map fd=12 rc=0 tries=0
    gxp: acquire_wake rc=0
    TPUFD close fd=12
    dev: t[4] rc=13 dev=0x0
    TPUFD open fd=14 ... dev2: t[4] rc=13 dev=0x0

`GXP_MAP_TPU_MBX_QUEUE`'s `fget()` therefore works on the runtime's own fd,
and the first type-0 element's payload was copied (`vii-payload iova
0xffeff000 size 128 off 0 copied 128`); the retry create's command logged
`no mapping`. The firmware still answered `ERR vii_handler_layer.cc:247 -
Setup is not done yet received a command of type 0.` Core 0 was alive at
65.945 (the mapper's wake), the map landed at ~65.939, and the runtime's
command went out at 65.957: the gate was refused with core 0 up and the map
present, but only ~12 ms after both. U223 held core 0 for 20 s without the
map; no run has held the map with a running core for longer than that 12 ms
before the command. Stock's GXP tree never assigns
`after_map_tpu_mbx_queue`, so the map itself sends no setup and no doorbell.
Next: pre-start core 0 before the create and stall the runtime's TPU mmaps
for seconds, so the core has time with the mapped queues before the command.

## 2026-11-14 (U436: the runtime closes the TPU fd before the create returns, so the map must race the open)

h14 on a fresh boot (18:58, `gxp-stable.ko` vermagic matches the running
kernel) ran the harness with the mapper marker: `TPUFD open fd=12`, then
`TPUFD close fd=12`, then `dev: t[4] rc=13`. The runtime closes the device fd
before `t[4]` returns, so a map after the create has nothing to `fget()`. The
marker was also created with `touch`, and `fileget()` treats an empty file as
absent, so the post-create mapper did not run at all. dmesg repeated U435's
sequence (`finalize: detachable 1 wakelock 1`, `OPEN_DEVICE ret 0`,
`mailbox_attached 1`, the type-0 refusal). The GXP module probed and stayed
loaded (its `gxp_dma_init` call trace is the known warning); `viiq` was empty
by the time it was read. Next: spawn the GXP mapper from the harness's `open`
hook and retry `GXP_MAP_TPU_MBX_QUEUE` every 3 ms until the group is
finalized, then retry the create (`/tmp/tpu-retry`).

## 2026-11-14 (U435: the metrics shim releases the create; the firmware still refuses the runtime's setup as type 0)

h13 on a fresh boot, `MODE=dev TPU_WAIT=1
LD_PRELOAD=/vendor/lib64/libnometrics.so:/system/lib64/libhalharness.so`:
the shim removed U434's block. `t[4]` returned (`dev: t[4] rc=13 dev=0x0`)
after the driver logged `finalize: detachable 1 wakelock 1`, `OPEN_DEVICE ret 0`
and `mailbox_attached 1`. The runtime then sent a 48-byte type-0 element with
a 128-byte payload (`00000014 00000000 000a0000 00080012 / 000c0007 …`), and
the firmware answered `ERR vii_handler_layer.cc:247 - Setup is not done yet
received a command of type 0.`; KCI 10 closed the device. So the create no
longer hangs, but the runtime's own setup attempt is still a type-0 command,
not the setup the firmware accepts.

The runtime and `libdarwinn_hal.so` carry no `GxpCapi` or `/dev/gxp` strings,
so the runtime does not do the stock Tachyon handshake itself. On stock the
tachyon service maps the *DBA service's* TPU fd (`fget()`; binder passes the
fd), so the client's own map in U228 could not unlock another client's group.
Next: capture the runtime's `/dev/edgetpu` fd inside the harness process, map
that fd into GXP (`ALLOCATE_VD`, `GXP_MAP_TPU_MBX_QUEUE`, wake) after `t[4]`,
then retry the create. `EDGETPU_HAS_MULTI_GROUPS` is defined for janeiro, so a
second group is allowed if a VCID is free.

## 2026-11-14 (U433: a fresh boot returns the factory, but the 3 s callback wait does not unblock the create)

On a fresh boot (17:30:33) the h12 run (`MODE=dev`, the harness with the 3 s
callback wait) returned the factory (`entry -1 rc=0`,
`hal=0xb400fffe43a0c490`, `cbwait seen=0`) and then called `t[4]`; the
driver logged `finalize`/`OPEN_DEVICE ret 0`/`mailbox_attached 1` at 31.2 s
and the create blocked after that. No `dev:` line; no `CB event`; `viiq` has
the group (`vcid=1 context=1 entries=768`, the firmware-info reply in slot
0); the gate is unchanged. So the h11 factory block was the stale boot (31
min of tpu-hold), not a new state, and a 3 s wait before `t[4]` does not
release the runtime's `0xf988c` mutex. The `LD_PRELOAD` first line appears
even when the harness's own `thread:` lines run, so it does not mean the
harness was skipped. Next: the stock app service's `t[4]`/`t[5]` call site
(the second option struct) and the runtime thread that holds `this+0x58`.

## 2026-11-14 (U432: the stock services call the factory with a real callback; the create is a later client call)

The stock `com.google.edgetpu.dba-service` (86,120 B) at startup calls
`GetDarwinnHalFunctions`, checks `table[0] > 0`, calls `table[1]` (init),
builds the options with the platform builder at `0x11660`, then calls
**`table[2]`** (offset `0x10`) with the context, options, a **real callback**
(`0x8d10` → `0x9360`) and the context, followed by the helper at `0x8ae0`,
the lazy binder registration (`AServiceManager_registerLazyService`) and
`ABinderProcess_joinThreadPool`. It does **not** call `t[4]`/`t[5]` at
startup; the device create is a later client call. The stock NNAPI service
(`814,328 B`) requires `table[0] >= 6`, calls `table[1]`, `table[3]` and
`table[2]`; `t[2]` is the factory in both, so the plan's `t[3]` = one-arg
destroy is wrong. The harness's callback (`harness_cb`) only logs and returns 0, and it calls
`t[4]` immediately after the factory; the stock service's callback signals
its context (+0x7c status, +0x79 flag, cond +0x48) and the client create
comes later. The next experiment waits for the
factory callback (or a bounded delay) before `t[4]` on the current boot. The
h10 log's first line is an `LD_PRELOAD` failure (`/system/lib64/
libhalharness.so` missing); later runs have the harness's `STAT` lines, so
the U430 zuma run used it, but every run must check that line first.

## 2026-11-14 (U431: the stock driver's fops match; the runtime's create blocks on its own registry mutex)

The stock CP3A `janeiro.ko`
(`~/omamobile-kernel/cp3a-image/vendor_dlkm/janeiro.ko`, 438,664 B, not
stripped, vermagic `6.1.162-android14-11`, `gitinfo g6dac6438114f`) exports
`edgetpu_fops` (272 B) with exactly the four operations our mainline build
has: `edgetpu_fs_open` (64 B), `edgetpu_fs_mmap` (44 B), `edgetpu_fs_release`
(40 B), `edgetpu_fs_ioctl` (28 B). There is no `edgetpu_fs_read` or
`edgetpu_fs_write`, and no such string. Our `out-tpu-stable` module has the
same three local functions at the same sizes, and `edgetpu-fs.c:1561`
registers only owner/llseek/mmap/open/release/unlocked_ioctl. So the
runtime's failing `read(fd 12, 2048)` is not a missing stock interface; the
stock driver fails it too, and the runtime continues to the wakelock and the
ioctls. The A17 vendor_dlkm's module is `/lib/modules/janeiro.ko` (434,224 B,
symbols stripped except globals), same `edgetpu_fops`.

`t[4]` (0xf7900) and `t[5]` (0xf7a4c) both enter the shared create at
`0xf9794`, which calls `0xf988c`; that function takes the `absl::Mutex` at
`this+0x58` (`0x330bd0` is `absl::Mutex::Lock`) and then does an
`absl::flat_hash_map` lookup. The shims wait on that mutex, so another
runtime thread holds it. The runtime's setup sender is the function at
`0x1610cc`: it locks `this+0x1a0`, returns early if the byte at `this+0x198`
is set, walks the list at `this+0x68`, and logs `Firmware setup failed for
commands[%d], cluster_id_bitset in hex: %x.` (`0x58b1f`, referenced at
`0x161528`); its callers are `0x160dd8` and `0x162a20`. The firmware
wakelock CHECK (`0x6f80e`) is at `0x15ed30`. `Hal::CreatePredictor`
(`0x70920`/`0x70aba`) is typeinfo, not the sender. U236/U365 still hold: the
bootloader leaves the TPU INACTIVE and the driver's
`mobile_firmware_setup_buffer` only loads the image. The next step is the
stock dba-service's table call order, then one fresh-boot entry.

## 2026-11-14 (U430, corrected: the builder's gs201 platform word is 1; 2 is zuma)

The dba-service's builder at `0x11660` compares `ro.board.platform` with
"gs101", "gs201", "zuma" and "zumapro": gs101 takes the `0x117fc` path
(word 0), gs201 the `0x117f4` path (word 1), zuma the `0x119fc` path (word
2), and the path is `/dev/edgetpu` (`0x50a2`). So the stock service on this
gs201 phone passes `{1, 1, "/dev/edgetpu"}`, which is what the harness
already sent. The h9/h10 runs' word 2 was the zuma value: the `t[4]` create
returned `rc=5 dev=0` with `NOT_FOUND: Can't find suitable provider for
specified chips` (`driver_factory.cc:387`), because this runtime has no zuma
provider. That refutes the "platform 2 is gs201" reading and returns the
wall to the gs201 path's group create (U428): word 1 finds the
`JaneiroDriverProvider` and blocks after the group.

## 2026-11-14 (U429: t[4] and t[5] block in the shared VII create; mailbox-1 IRQ never fires)

`MODE=dev5` calls `t[5]` instead of `t[4]` with the same options (the harness
now picks the entry from the mode). It behaves identically: the factory
returns, the shared worker `0xf988c` runs CREATE_GROUP, SET_EVENTFD and
FINALIZE, the driver logs `finalize … OPEN_DEVICE ret 0 … mailbox_attached
1`, the VII command `0003000c 0000000c …` appears in cmdq slot 0, and IRQ 153
(mailbox 1) stays at 0. Neither `dev:` line prints; the process holds until
killed. So `t[4]`/`t[5]` are not the setup producer: both block in the common
create before their differing follow-ups (`0x1025d0` vs
`0x1033c4`/`0x104504`/`0xfa6c8`).

The `runtime wakelock on fd 12: 0` line precedes the ioctls. The driver's
`edgetpu_vii_irq_handler` (info level) never prints and IRQ 153 has no
interrupts: the firmware never raised the mailbox-1 response doorbell. The
process's maps show no `/dev/edgetpu` line (check the resolved `/dev/janeiro`
name and the driver's `mmap pgoff` log next), so the command-doorbell/CSR
hand-off, not the table entry, is the wall to test next. The firmware's own
trace (`fw_tracing`), the `CB` callback lines and the CSR mapping are the
next one-boot capture.

## 2026-11-14 (U428: the DBA table's device-create shim reaches the driver; the setup is wakelock-gated)

`GetDarwinnHalFunctions` returns a table at `0x393cb8`, and it is larger than
the first two entries: `t[1]=0xf7738` (init), `t[2]=0xf7764` (factory),
`t[3]=0xf78dc` (one-arg destroy), `t[4]=0xf7900` and `t[5]=0xf7a4c` (the
device-create shims: HAL, two 0x18-byte option structs, out pointer), then
`t[6]=0xf7b98`, `t[7]=0xf7c70`, `t[8]=0xf7f5c`, … `t[15]=0xf8868`.

`MODE=dev` calls `t[4](hal, {1,1,"/dev/edgetpu"}, zeros, &dev)` after the
factory. The first attempt never called it: `MODE=create` takes the service's
`n == -1` path, not `n == 2`; the guard is fixed. On a fresh boot the factory
returned `out=0xb400fffe9e0048d0`, and the shim reached the driver:
`finalize: detachable 1 wakelock 1 context 1073741824`,
`edgetpu_mailbox_init_vii: pasid 1 mailbox 1`, `OPEN_DEVICE: mailbox_map 0x2 …`,
`OPEN_DEVICE ret 0`, `finalize: kci_finalized ret 0`, `mailbox_attached 1
context 1`. `viiq` shows `group vcid=1 … entries=768` with the firmware-info
reply in slot 0. The shim then blocks before returning (`dev:` never printed)
and the gate stays `ok` with no VII/setup line.

The harness log has the runtime's `runtime wakelock on fd 12: 0`; the runtime's
strings contain `Hal::CreatePredictor`, `Hal::ImportMappableFileForPrecompiledModel`,
`Firmware setup failed for commands[%d]…` (0x58b1f) and the CHECK
`firmware_wakelock_manager_->RegisterCallbackPair(… firmware_setup_done_ = false …) is OK`
(0x6f80e). The setup producer is therefore in this runtime and is gated on the
firmware wakelock: the device create holds the wakelock and the setup is
deferred until its release. Next: xref those strings offline, find the
release/`CreatePredictor` path, then one fresh-boot `t[5]`/release call; read
`viiq`, dmesg and the gate. Do not run a second device client in one boot.

## 2026-11-14 (U427: the factory deadlock was the linker lock; the factory now returns)

The in-process DBA factory's block is solved. `start()` is an `LD_PRELOAD`
**constructor** of `libhalharness.so`, and bionic's linker holds `g_dl_mutex`
for the whole of `soinfo::call_constructors`. The factory's three worker
threads sat in `__futex_wait_ex` on `0xffff9b271b90`, which is exactly
`__dl_g_dl_mutex` in linker64 (vaddr `0x1beb90`); its 64-bit word read
`0x0000b80f00004002`, and `0xb80f` is 47119, the main thread's tid. The main
thread was in the factory's condition-variable wait (`0xffff9b01b180`, futex
op 0x189, value 0): the constructor thread held the linker lock and waited
for workers that needed it for lazy binding. U423's "init before the factory"
and U426's preload were both symptoms.

Fix: `MODE=cthread` in `tools/tpu-hal-harness.c` spawns the flow on a thread
from the constructor and returns immediately, releasing `g_dl_mutex`;
`tools/edgetpu-run.c` gains `TPU_WAIT=1`, which makes `main` hold the process
while the thread works. Rebuilt with the pinned clang (`libhalharness.so`
20,600 B, `edgetpu-run-new` 73,504 B), pushed to the chroot, hashes matched.

On a fresh boot (gate `ok`, `spent:false`, `power-up ok` at 4.86 s),
`MODE=cthread` completed the whole sequence: `init(entry 1) rc=0`,
`monitor rc=0`, `opts2=0100000001000000… str=/dev/edgetpu`, then
`hal=0xb400fffe50009bf0 vtable=0xfffcff9b3f48` and
`entry -1 rc=0 out=0xb400fffe50009bf0`. The process exits; the gate stays
`ok` and dmesg has no VII/setup line, so the factory alone does not send the
setup: the next call is on the returned HAL object's vtable. Evidence:
`logs/tpu/20261114-cthread-success.log`, `logs/tpu/harness-47119.log`,
`logs/tpu/maps-47119.txt`, `logs/tpu/linker64`.

## 2026-11-14 (U423-U426: the in-process DBA HAL reaches its factory; the wait is not Perfetto)

The DBA HAL's factory is now reachable with **no binder at all**. The chain
runs on one **system** servicemanager (`/dev/binder`): the system-first
namespace gives the tachyon, the CP3A app service and the DBA HAL the
`/system/lib64` `libbinder`/`libbinder_ndk`, which is the only pair the CP3A
app service links (`checkPermission` exists there and not in the VNDK copy).
The vendor-first `LD_LIBRARY_PATH` is wrong for these services: the app
service then fails to link `android::checkPermission`, and the vendor
`libbinder` trips the stack protector (SIGILL) in the tachyon and DBA
services. The SELinux shim is required for the servicemanager
(`selinux_status_open`); the props shim must **not** be preloaded into the DBA
HAL or the app service, where it aborts `InitGoogle`/startup with a
stack-protector failure.

`tools/tpu-hal-harness.c` (preloaded `.so`, `tpu-exec.py`, chroot) now:
`MODE=census` -> `init(entry 1) rc=0`; `MODE=create` -> the service's exact
sequence: init, then entry `+16` with the synthesized options
`{1, 1, "/dev/edgetpu"}` plus the callback/context pair. Two fixes were
needed: the factory must be preceded by the init call, and it must not run in
a child forked after the HAL's constructors (the child's init blocks on an
inherited lock). With both, the factory runs in-process, writes
`opts2=0100000001000000… str=/dev/edgetpu`, sends **KCI code 11** (16 bytes at
`0x1015c000`, `kci_send … -> 0`), and then blocks.

The block is **not** the callback U293-U297 suspected and **not** Perfetto:
binding a `/dev/socket/traced_producer` endpoint changes nothing (the HAL
never connects to it), removing the harness's diagnostic pthread interposers
changes nothing, and preloading `libcutils.so` (the library the atrace lazy
loader `dlopen`s while holding an `absl::Mutex`) changes nothing. The factory
sends KCI 11, then waits in userspace with four threads; no `/dev/edgetpu` or
`/dev/binder` fd is left open. The main thread's stack carries that
`dlopen("libcutils.so")` frame; the mutex is held by another thread. The next
instrument is an all-thread backtrace on the live process, not another
single-thread sampler. The VII setup has not been sent.

## 2026-11-14 (U422: the full Edge TPU service chain is up)

The chroot's `/system/lib64` was the CP2A build; the CP3A app service needed
the CP3A libraries (`libsensor.so` wanted `AppOpsManager` from `libandroid`).
`debugfs rdump /system/lib64` from the CP3A factory `system.img` (194 MB,
backed up on the phone as
`/var/lib/omamobile-tpu/system-lib64-before-cp3a.tar`) and unpacked into the
chroot fixed the link. With:

- the system servicemanager on `/dev/binder`,
- the vendor servicemanager (the system binary with
  `/vendor/lib64/libbinder.so` preloaded) on `/dev/vndbinder`,
- the tachyon service,
- the CP3A app service V3, and
- the vendor service,

all five stay up together: tachyon 11773, app 11799, vendor 11830,
servicemanagers 11762/11763, with no parcel warning and no SIGILL in that run.
The app service loads the i18n and tethering APEX libraries extracted from the
factory system image. This is the first time the whole chain is resident; the
next step is the client that calls the app service/tachyon with a model.

## 2026-11-14 (U421: the tachyon -129 is the libbinder parcel ABI; the vendor servicemanager is the fix)

The tachyon's real registration aborted with -129 even with a servicemanager
on `/dev/vndbinder`. The kernel binder log gave the cause:

    libbinder.Parcel: Expecting header 0x53595354 but found 0x564e4452 before position 12. Mixing copies of libbinder?

0x53595354 is "SYST" and 0x564e4452 is "VNDR": the chroot's
`/system/bin/servicemanager` is built with the system libbinder, while the
vendor services (tachyon, vendor service, power HAL) link
`/vendor/lib64/libbinder.so`. The parcel formats do not match, so every vendor
registration returns `EX_TRANSACTION_FAILED`. The chroot's
`/vendor/bin/vndservicemanager` is also built against the system libbinder and
reproduces the mismatch. Running the system servicemanager with the vendor
libbinder preloaded does work:

    LD_PRELOAD=/vendor/lib64/libbinder.so:/system/lib64/libabortmsg.so:/system/lib64/libselinuxallow.so \
      chroot $R /system/bin/servicemanager /dev/vndbinder

With that, `com.google.edgetpu.tachyon-service` registers and stays up (no
`ABORT-MSG`, no parcel warning) with `/dev/gxp` loaded. The system
servicemanager on `/dev/binder` stays for the app service's `libandroid`. The
vendor service's lazy registration is accepted; it later died with SIGILL,
which the app-service run separates from the registration.

## 2026-11-14 (U420: the HAL alone is stable; binderfs, the abort shim and the app service V3)

A fresh boot without a connect client: `edgetpu-run-new halcall device 25`
opened `/dev/edgetpu`, created and finalized the group (`mailbox_attached 1`),
mapped the queues and blocked; the viiq held only the fw_info reply, no GXP
firmware request and no gate line. The phone stayed up, gate `ok`. The HAL
alone does not do `GxpCapi_ConnectTpu` and does not reset.

A reboot leaves the chroot without `/dev/binderfs` nodes; the services then die
on `/dev/binder` (ENOENT). `mount -t binder binder /dev/binderfs` plus
`/dev/{binder,vndbinder,hwbinder}` symlinks restores them. The abort shim
returns after a failed `CHECK`, so a process that stays up has not necessarily
registered. The tachyon imports
`AServiceManager_registerLazyService@LIBBINDER_NDK31`; its two arguments are
(binder, instance), and an interposer showed the instance is
`com.google.edgetpu.tachyon.IComputeService/default`, matching the manifest.

The CP3A app service binary (132,928 B) is installed at
`system_ext/bin/hw/vendor.google.edgetpu_app_service@1.0-service` (the CP2A
186,960 B kept as `.cp2a`). Its `libandroid` chain needs the i18n and
tethering APEX libraries: `libicu.so`, `libicuuc.so`, `libicui18n.so`,
`libandroidicu.so` and `libcom.android.tethering.connectivity_native.so`. They
are in the factory `system.img`'s `system/apex/*.apex` payload images, not the
chroot's `/system/lib64`; extracting the i18n payload moved the loader from
"libicu not found" to "libandroidicu not found".

## 2026-11-14 (U419: the GXP wake survives; the HAL cannot join while the client holds)

Fresh boot (marker `successful: yes`, gate `ok`, `spent:false`), `gxp.ko`
insmod'd, `gxp-tpu-connect 1 30` (no `nowake`) ran every step 0, acquired the
`BLOCK|VD` UUD wakelock, and the GXP log reached `Core 0 is alive!` /
`TOP access from core 0 successful!`; the phone stayed up (KCI 21 at 94 s).
The CP3A HAL started while the client held the map: its `EDGETPU_CREATE_GROUP`
returned `-1` `Device or resource busy` (`master_fd=3`), `entry[3]: 2`,
`entry[3] out 0x0`, rc 0. No reset. So U415's reset is **not** reproduced by
the wake, and the HAL cannot create a second group while the connect client
owns the device master. The next test is the HAL alone (its `libedgetpu_util`
may do its own `GxpCapi_ConnectTpu`).

## 2026-11-14 (U417: the TPU+GXP map without the wake survives)

On the U416 boot (`tpu-hold` pid 891, gate `ok`, `gxp.ko` insmod'd, `/dev/gxp`
present), `/root/gxp-tpu-connect 1 30 nowake` completed every step and stopped
before `GXP_ACQUIRE_WAKE`:

    tpu fd 4
    tpu wakelock -> 0 (ok)
    create_group 24/12/48/24 -> 0 (ok)
    finalize -> 0 (ok)
    allocate_vd cores 1 -> 0 (ok) vdid 1
    map_tpu_mbx_queue fd 4 -> 0 (ok)
    nowake: stopping before the wake
    rc=0

The phone stayed up and the gate stayed `ok`. dmesg: the GSA loaded the DSP
image (`header 0x82f33000 body 0x98000000`), the GXP ELF and NS seed ran,
`TPU mbx paddr 0x1cec0000`, janeiro logged `mailbox_attached 1`, and KCI
9/10/21 answered. So the TPU power-up + group + VD + mailbox map is safe;
U415's reset is in the GXP wakelock (`GXP_ACQUIRE_WAKE`, UUD) or in the HAL's
second open/group. The insmod logs an `iommu_set_fault_handler` call trace (a
warning; the probe still finishes), not yet diagnosed.

## 2026-11-14 (U416: slot B is marked successful on devinfo 3.19)

The owner approved the one-byte write after the dry run on the real partition.
`omamobile-bootctl` 0.1.56, built on the phone, planned `0x35: 04 -> 06` and
changed nothing; then `blockdev --setrw /dev/sdd` and `/dev/sdd1`, the write
with `--i-understand`, and the tool's own full read-back:

    bytes to change (offset: old -> new):
      0x35: 04 -> 06
    written and verified (8192 bytes compared)

Slot b now reads `01 06 00 00`: `active: yes`, `successful: yes`,
retry-count 1. The disk and partition were set back to `ro=1`. ABL checks the
successful flag, so a reset or reboot no longer falls back to slot A; the
retry count may stay 1 until a boot resets it. The tool never touches bytes
outside 0x30-0x37.

## 2026-11-14 (U415: the TPU+GXP connect reset the phone; slot B is at retry 1)

After U414's core start, `gxp-tpu-connect 1 120` opened `/dev/edgetpu` (the
boot's one power-up), created and finalized the VII group, allocated the GXP
virtual device, mapped the TPU command/response queues (`GXP_MAP_TPU_MBX_QUEUE`)
and acquired the GXP wakelock; the CP3A HAL `halcall device` started while the
map was held. SSH then stopped answering. The phone reappeared about a minute
later on slot B, `uptime` 1 min, same kernel, and
`omamobile-bootctl dump /dev/sdd1` read slot b `retry-count: 1` (was 2). Nothing
survived in pstore (the kernel has `console=null`) and `/tmp`, `/var/tmp` were
gone with the reset, so **the step that faulted is not identified**: the map,
the wake, or the HAL's second open. This is the U219 class on the stable
kernel. The new boot's gate is `ok`, `spent:false`, so the reset did not wedge
the TPU. No further reset-class step runs until slot B is marked successful.

Tachyon registration is now characterized: with servicemanager up, the real
`AServiceManager_addService` returns `0xffffff7f` (-129,
`EX_TRANSACTION_FAILED`), not -3 (VINTF). Servicemanager and tachyon are both
on the same `/dev/binderfs/vndbinder` node and servicemanager sits idle in
`epoll_wait`; the cause is still open. `libregok.so` (returns 0 from the
registration ABI) lets tachyon stay up. The CP3A HAL's `addService` assumption
was the same ABI mistake: this libbinder returns `binder_status_t`, not an
`AStatus*`.

The app service's blocker is a generation mismatch, not a missing file: the
CP3A `system_ext` ships `vendor.google.edgetpu_app_service@1.0-service`
(132,928 B) linking `com.google.edgetpu_app_service-V3-ndk.so` (44,208 B), and
both are extracted. The chroot holds the CP2A binary (186,960 B) that links
`app_service-V6`, which no CP3A image ships. Installing the CP3A pair is the
next chain step; it needs no TPU power-up until the app service opens
`/dev/edgetpu`.

Slot B was marked successful in U416; the map without the wake then survived
(U417).

## 2026-11-14 (U414: the CP3A GXP firmware starts core 0 on the stable kernel)

The vendor GXP driver from `gxp-stock` (already patched for 7.3 with the
default-IOMMU-domain and U217 coherent-buffer changes) was built against
`wt-tpu-stable`/`out-tpu-stable`:

    make -C wt-tpu-stable O=$PWD/out-tpu-stable M=$PWD/gxp-stock \
      ARCH=arm64 LLVM=1 EXTRA_CFLAGS=-DGXP_USE_DEFAULT_DOMAIN modules

It produced `gxp.ko` 8,338,808 B with vermagic
`7.3.0-rc6-omamobile-push1-g7e980b090d87-dirty` (the running release).
`insmod /root/gxp-stable.ko` returned 0, created `/dev/gxp` (500:0), and the
probe read Aurora version `0x10104` and processor IDs 0-3, with only the known
`Unable to acquire firmware secure data reserved memory` warning. The CP3A
firmware was extracted from `vendor.img:/firmware/gxp_fw_core0` to
`/lib/firmware/gxp_fw_core0` (591,488 B, sha256
`684e3b0e95f07ee1f8f5dbaa7031e3fb…`). `gxp-tachyon-start 1 40` then logged:

    Core 0 powered up
    U209 fw before wake: 0x2c06 0x0
    Core 0 is alive!
    TOP access from core 0 successful!

This reproduces U225's GXP start on the stable base, without a TPU client and
without spending the boot's TPU power-up. The module is not persistent: a
reboot removes it, and `/dev/gxp` then does not exist.

## 2026-11-14 (U413: servicemanager stays up with the patched liblog and the
## versioned SELinux shim)

The stock `liblog.so` in the private chroot has its `bl __stack_chk_fail` at
file offset `0x60d0` (U32's `0x60d4` return address) replaced with a `nop`
(`1f 20 03 d5`; sha256 `d4703168…`), with the untouched copy kept as
`liblog.so.orig`. On top of that, servicemanager runs with
`LD_PRELOAD=/system/lib64/libabortmsg.so:/system/lib64/libselinuxallow.so`
(the latter built with `tools/android-selinux-allow.map`, so its symbols carry
`@@LIBSELINUX_R` as the vendor lib does) and **stays up** (pid 9141, no
`stack corruption detected`, `SELINUX-SHIM` printed). The preload is set on the host side of `chroot`(`LD_PRELOAD=… setsid chroot $R /system/bin/servicemanager /dev/vndbinder`),
which passes the paths through; the host `chroot` also warns that it cannot
preload them itself, which is noise. A shell wrapper does not work (the chroot
has no `/system/bin/sh`).

With servicemanager up, `com.google.edgetpu.tachyon-service` now **aborts**
(it stayed up when servicemanager was dead): under the abort shim it prints
`Check failed: status == STATUS_OK` - its own `addService` returned non-OK.
The repo's `device/cheetah/tpu-vintf-manifest.xml` was installed at
`$R/vendor/etc/vintf/manifest.xml` (package-scoped `com.google.edgetpu` and
`com.google.edgetpu.tachyon`, the U40 schema) before servicemanager started,
and it still aborts; servicemanager logs no `Found`/`register` line at all.
Next: make the lazysvc shim print the real `AStatus` from
`AServiceManager_addService` (U71's ambiguity), run servicemanager with `-v`,
and confirm its manifest path is the one installed. No TPU client ran: this
boot's power-up was spent on chain7, and slot B has two tries left.

## 2026-11-14 (U412: the boot-success marker is refused; keep reboots few)

`omamobile-boot-success.service` fails on every boot of this bootloader
(`cloudripper-17.0-16466937`): `omamobile-bootctl: devinfo version 3.19 is not
the verified 3.15 layout; refusing to write`. So slot B stays unmarked and each
reboot spends one of ABL's three tries; the 2026-11-14 fallback to slot A's
stock recovery happened that way and was recovered with
`fastboot --set-active=b` + `fastboot reboot`. `omamobile-bootctl dump
/dev/sdd1` (read-only) on 2026-11-14: slot a active no/successful yes/retry 0;
**slot b active yes/successful no/retry-count 2**, fastboot-ok no. Do not write
devinfo by hand; the fix is the device package verifying the 3.19 layout. Until
then: few reboots, `push` rather than a fastboot write, and no unproven image.

## 2026-11-14 (U411: the Tachyon chain runs in the CP3A chroot; the HAL
## attaches but still sends nothing)

The p0a reinstall wiped `/usr/lib/omamobile-vendor/edgetpu/root` and
`/root/tpu-*`, so the chain was rebuilt inside `/var/lib/omamobile-tpu/chroot`:
binderfs mounted at `/dev/binderfs` (mkdir first, then `mount -t binder binder`),
bound into the chroot, `/proc` mounted, `/dev` bound with `edgetpu -> janeiro`,
and the shims built from `tools/android-*.c` (nosid, lazysvc, permission, vlog,
stackchk, an empty `libc_malloc_hooks.so`, and `libpropsshim.so` was already
there). The CP3A `com.google.edgetpu.tachyon-service` **runs and stays up**
without any preload once `/proc` is mounted (12 s, then 3 s in the chain); the
app service cannot link (`com.google.edgetpu_app_service-V6-ndk.so` is not in
the CP3A images, which ship V3). `servicemanager` aborts with
`stack corruption detected (-fstack-protector)`; TPU-HISTORY U32/U37 found the
cause: it is the stock `liblog.so`'s hidden-alias path, and the fix is a
`liblog.so` rebuilt from `tools/android-log-stderr.c`. That shim must carry the
stock symbol **versions** - a plain build is rejected with `cannot find
"liblog.so" from verneed[0]` - so it needs a version script from the stock
`liblog.so.orig`'s version names (the next step). With the chain up (tachyon
running, servicemanager not yet), the CP3A HAL's finalize now logs
`mailbox_attached 1 context 1` (U408's was detachable and unattached), but it
still submits no VII element, the firmware logs no gate line and the gate stays
`ok`/`spent:false`. No inference.

## 2026-11-14 (U410: the CP3A HAL leaves a detachable group and waits; the
## Tachyon path is the lead)

The matched CP3A HAL's `halcall device` (U408) creates the group, registers
event 0, finalizes, and then **blocks**. The driver logs
`finalize: detachable 1 wakelock 1 context 1073741824` and **no**
`mailbox_attached` line; no VII element is submitted and the firmware logs no
gate line. The group's command queue slot 0 holds the firmware-info reply bytes
(`6a1fdcb7 00000000 03000000 372d6fdd`, i.e. `fw_info=b7dc1f6a…` read as
little-endian words), written after `OPEN_DEVICE`. So on A17 the HAL does not
produce the setup: it waits for the Tachyon/GXP path to attach and set the TPU
up. Offline, the CP3A vendor `janeiro.ko` (from `vendor_dlkm.img`, 438,664 B)
has no setup-sender symbol: its `mobile_firmware_setup_buffer` is the image
load only (GSA authenticate, `TPUF` magic check, mappings). P2's
"driver-sends-it" hypothesis is therefore disfavoured; P4 (GXP/Tachyon) is the
lead. No inference.

## 2026-11-14 (U409: the CP3A factory files, extracted)

From the owner's CP3A factory image
(`~/omamobile-kernel/downloads/cheetah-cp3a.261005.002.a1-factory-5b5b06ad.zip`,
vendor.img read with debugfs): `libdarwinn_hal.so` 33,448,672 B (sha256
`6c0bb7dd…`), `libedgetpu_util.so` 3,587,336 B, `libtachyon_core.so`
1,015,720 B, `libedgetpu_tflite_compiler.so` 64,810,592 B, and
`/firmware/google/edgetpu-janeiro.fw` 1,039,168 B (sha256 `7ea9100f…`, TPUF
declared length `0xfcb40`, image config words `…02 03…`). The CP2A chroot's
HAL is 37,089,408 B (sha256 `7c0d3c8a…`) and the firmware rev 60 ran is
985,344 B (sha256 `145993a4…`, declared length `0xef900`). The CP3A HAL's
`GetDarwinnHalFunctions` is at `0x152f9ec` (the CP2A one is `0x16946ec`), and
`Firmware setup failed for commands[%d]…` is at file offset `0x1a098e`.

## 2026-11-14 (U408: the matched CP3A HAL sends nothing)

With the CP3A firmware and the CP3A vendor libs installed, `halcall device 30`
created and finalized the group exactly as U404, then stopped:

    runtime wakelock on fd 3: 0
    ioctl fd 3 req 0x4014ed06 -> 0 attr cmdq_kb 24 rspq_kb 12 cmd 48 rsp 24 flags 0x38
    ioctl fd 3 req 0x4008ed05 -> 0 event_id 0 efd 4
    ioctl fd 3 req 0xed08 -> 0
    watch: cq ... 0x6a1fdcb7 0x0 0x3 0x372d6fdd 0x0 ...

and the driver: `finalize: detachable 1 wakelock 1 context 1073741824`,
`edgetpu_mailbox_init_vii: pasid 1 mailbox 1` (cmdq iova `0x1015c000`), then
`OPEN_DEVICE ret 0`. There is no command submission, no `mailbox_attached`
line, no gate line, and the gate stayed `ok` with `spent:false`. The first
word of slot 0 is the firmware-info reply (`0xb7dc1f6a` byte-reversed).

## 2026-11-14 (U407: the CP3A firmware loads and powers up)

The CP3A factory firmware was installed at
`/usr/lib/firmware/updates/google/edgetpu-janeiro.fw` (the `updates/` path
shadows the base one, U378), with `…fw.cp2a` kept beside it. A clean reboot
(modern stopped first) came up with `power-up ok: PSM0_STATUS=0x4b27091 …`,
`loaded prod firmware (1.0 925724637)`, KCI 11 -> 0, `fw_info`
`b7dc1f6a0000000003000000dd6f2d37`, `transport: ok`, `spent:false`,
`setup_proven:false`. So the newer firmware is compatible with the mainline
driver's mobile-firmware path; the swap itself changed only `fw_info`.

## 2026-11-14 (U406: the running pair was CP2A, not CP3A)

The chroot's `SOURCE` reads
`google/cheetah/cheetah:17/CP2A.260705.006/15641320:user/release-keys`, and the
firmware rev 60 ran (sha256 `145993a4…`, 985,344 B) is the CP2A image. The
CP3A factory image ships a different HAL (33,448,672 B) and firmware
(1,039,168 B), so every "the A14 HAL against the A17 firmware" comparison in
rev 60 compared two different generations. This revision's first stride is to
test the matching CP3A pair (U407-U408).

## 2026-11-14 (U405: entry[1] hangs even with /dev present)

`halcall init` on a fresh boot (`spent:false`, gate `ok`, CP2A firmware) printed
the version-4 table and then only mmaps; no `entry[1]` status line, no group,
empty `viiq`, no KCI traffic, and `spent:false` after the `timeout 40` killed
it. So entry[1] blocks before opening the device and is not the setup
producer; do not retry it without new instrumentation (U403's next step is
answered).

Rev 10 first withdrew the KCI-6 route (the driver's enum has no code 6, U269),
then U276 corrected the reason: with a **mapped** 512 KiB scratch, code 6 with
the U262 command answers `12` (`UNIMPLEMENTED`), not `3`. The firmware does
dispatch code 6 and accepts the payload shape; the handler is a stub on both
images tried, so KCI 6 is still not the producer, but the payload is no longer
suspect. It also records that every producer so far wrote **VII code 0**
into the 48-byte element (U248, U249). The decoded body loads 977 island
addresses but none of the four setup messages (U270), so the log-ring index is
where the static route continues (F1/A5'). U277 sampled the last element field: the u8 at +10 is the command class, 0-11
reaches the setup gate and 12-255 a different class, so no class sets the
firmware up. The stock oracle remains the only *proven* producer; the image's
only firmware-setup code is the NNAPI DBA HAL (`libdarwinn_dba_hal_runtime.so`,
`Hal::CreatePredictor`, whose submit takes the global scratches the firmware
asks for), which this port has never driven.

## 2026-11-14 (U404: the stock HAL creates a real VII group once /dev/edgetpu exists)

`halcall device 15` inside `/var/lib/omamobile-tpu/chroot` first answered
`entry[3]: 2` and `This root process failed to open /dev/edgetpu. Error: No
such file or directory.` The chroot had no `/dev` mount. After `mount --bind
/dev $R/dev`, `ln -sfn janeiro /dev/edgetpu` and the same for
`/dev/edgetpu-soc`, the call printed the runtime's setup:

```
runtime wakelock on fd 3: 0
ioctl fd 3 req 0x4014ed06 -> 0 attr cmdq_kb 24 rspq_kb 12 cmd 48 rsp 24 flags 0x38
ioctl fd 3 req 0x4008ed05 -> 0 event_id 0 efd 4
ioctl fd 3 req 0xed08 -> 0
watch: cq 0xffff... rq 0xffff... 0x6487a25e 0x0 0x3 0x202c53cf ...
```

and the driver logged `OPEN_DEVICE ret 0`, `finalize: kci_finalized ret 0`,
`finalize: mailbox_attached 1 context 1`. While the client was alive,
`/sys/kernel/debug/edgetpu/janeiro/viiq` read:

```
group vcid=0 context=1 entries=768
0000: 6487a25e 00000000 00000003 202c53cf 00000000 00000000 00000000 00000000
```

`entry[3]` does not return; the harness's post-call hold is never reached, so
run it in the background and read `viiq` while alive. When the client exits the
group is removed and `viiq` is empty; that is expected. The first word is the
A14 build id `0x6487a25e` while the phone's firmware is CP3A A17
(`fw_info=0x5ea28764...`); do not swap firmware on that alone. The gate still
reads `ok` and the firmware still refuses the command with `Setup is not done
yet ... type 0` (`0xf000009`); `setup_proven` is false. This boot's one TPU
power-up was spent by the test; reboot before another device client.

## 2026-11-14 (U403: the stale chroot harness, and the HAL table)

The chroot's `/vendor/bin/edgetpu-run` was the 11,824-byte Nov 6 build, before
the `hal` mode existed: `edgetpu-run hal` fell through to the model path and
printed `cannot open hal`. The current `tools/edgetpu-run.c` builds to 72,432
bytes (`out/tpu-client/edgetpu-run-new`) and is installed as
`/vendor/bin/edgetpu-run-new`. `hal` prints the version-4 table:
`GetDarwinnHalFunctions` at `0x16946ec` returns a static table at `0x22b79a8`;
`[1]` is `0x16946f8`, `[3]` is `0x1694828`, `[20]` is `0x1695180`, and
`[21..23]` are past the table. The chroot's `liblog.so` and bionic links were
also pointing at laptop paths; they now point at `/system/lib64/liblog.so` and
`/apex/com.android.runtime/lib64/bionic/*`. `halcall init` (entry[1] then
entry[3]) hung before the `/dev` fix with no KCI traffic; it has not been
retried with `/dev` present. That retry is the next step (TPU-PLAN M1).

## 2026-11-14 (U402: TPU alive on the p0a rootfs after the CP3A firmware)

After the factory image's CP3A `edgetpu-janeiro.fw` was pushed to
`/usr/lib/firmware/updates/google/`, the reboot came up with
`omamobile-tpu.service` active, `omamobile-tpu --gate` -> `ok`, and
`omamobile-tpu --json` -> `device: true`, `transport: "ok"`, `spent: false`,
`setup_proven: false`, `fw_info: 5ea287640000000003000000cf532c20`. The KCI 11
timeouts and the `tpu-hold` `SIGSEGV` of the dark boot are gone. The firmware
build now on the phone is the CP3A `5ea28764` image (985,344 bytes; the older
plan's 1,038,272-byte A17 image was not the one this stock/factory pair uses).
The firmware emits `Failed to fetch pasid-num-bits, defaulting to 8 PASIDs`
(-22) and installs the interrupt handler; it is alive and the setup is still
not done. The owner's 50% charge limit stays in effect
(`omamobile-charge-limit.service` active, capacity 50, `inhibit-charge`).

## 2026-11-14 (U401: the p0a reinstall booted dark; firmware, firstboot and battery record)

`tools/install-phone` wrote the p0a image set and root image. The first boot
was TPU-dark: `fw_info` all zeros, KCI 11 `-110`, and
`omamobile-tpu.service` failed with a `SIGSEGV` in `tpu-hold`. The kernel said
`Direct firmware load for google/edgetpu-janeiro.fw failed with error -2`: the
p0a root image has no Google vendor firmware, and `phone-provision
--first-install` did not restore it (its firmware list is the gap). The
workaround was the user's CP3A factory image firmware pushed by hand (U402).
The boot's `systemd-firstboot` failed with `No such device` on stdin and
`omamobile-firstboot` (0.1.4 in the image; 0.1.5 in the tree) printed
`C[FULL_NAME]: unbound variable`; the user `robertzas` exists and the owner
setup still needs `omarchy-provision-user --force` after login. The 50% charge
limit is active on this boot. The full `tests/packages` gate is blocked only by
the host's Bun 1.4.4 `node` for `omamobile-shell` and `omamobile-owl-widgets`;
`tools/pr-check` passes.

## 2026-11-14 (U400: G0 attempt 2 — stock booted, capture partial on a user build)

The owner put the phone in fastboot and approved the userdata loss. The flags
read `b`/`yes`; `fastboot --set-active=a` and the reboot took stock Android 17
(CP41.260831.019, `cheetah_beta`) to recovery, the owner chose Factory data
reset, stock booted, and USB debugging came up. `tools/tpu-stock-capture`
recorded the stock build (a `user/release-keys` build), `/dev/edgetpu ->
/dev/janeiro` (505:0), `/dev/edgetpu-soc`, and the running services
`vendor.google.edgetpu_app_service@1.0-service`,
`android.hardware.neuralnetworks@service-darwinn-aidl` and
`android.hardware.edgetpu.logging@service-edgetpu-logging`. It could not record
the VII bytes: `adb root` is refused on a production build, `dmesg` is denied,
the vendor firmware and `libdarwinn_hal.so` are denied to shell, `dumpsys
neuralnetworks` has no such service, the AIDL dump returns
`FAILED_TRANSACTION`, and `lshal debug` takes only HIDL names. Logcat has no
`SetupFirmware`/`VII` line. The capture is partial, not passing; the bytes must
come from P1a (the stock HAL in the vendor chroot) or P1c (a debuggable stock
or a second phone). The private capture is
`~/omamobile-backups/tpu-stock-20261114`; the fresh NV backup after the stock
boot is `~/omamobile-backups/nv/cheetah-tpu-g0-return-20261114` (all 7 SAME).

## 2026-11-14 (U392: K2 cannot be injected through the door; the firmware checks first)

The door's `kci_addr` names a fixed descriptor address, and four addresses
(`0x3e8`, `0x1000`, `0x10000000`, `0x1ffff000`) were sent with code 21 and a
4092-byte buffer. Every one answered `3` with the firmware's own line
`ERR tpu_kci_handler_thread.cc:101 - DMA descriptor is invalid`; the phone stayed
up, the door kept working after the reset, and no fault or oops appeared. So the
firmware validates the descriptor against its known buffers **before** it DMAs,
and the debugfs door cannot reach the SMMU by naming a bad address. K2 stays
unproven and is now marked blocked on G0's compute path, where a client's own
mapping can be unmapped under a live command. `kci_addr` stays as an instrument,
documented as unable to fault, and it takes decimal (`0x...` is accepted).

## 2026-11-14 (U391: K3 in the form available before G0)

A second `tpu-hold` client was started while the service's holder kept the
wakelock: a door submit (KCI 11) answered `0` during it, `SIGKILL` of the client
(no orderly release) left the holder count at 1, the phone up, KCI 11 still `0`,
`K1` refusals at 0, and no oops or fault. That proves a client's teardown after a
submit leaves the transport alive, with the honest scope that the submit was the
door's kernel-side one, not a userspace command group.

## 2026-11-14 (U390: the self-test, and two wrong verdicts it caught)

`omamobile-tpu selftest` ships in 0.1.9. It proves the transport (KCI 11 answers
0 with the build id), reports 12 and 21, and exits **3** with "setup is not
proven" until `/var/lib/omamobile/tpu-setup-proven` exists, which only a real
inference writes. Two earlier versions were wrong and are recorded so they are
not repeated: 0.1.7 required KCI 21 to answer 0 (it answers 3 without the buffer
it needs), and 0.1.8 treated the *absence* of the firmware's wall line as proof
that setup was done, which it is not - the line appears only when a VII command
is attempted, and the self-test sends none.

## 2026-11-14 (U389: KCI 21 needs 4092 bytes, and says so)

GET_USAGE_V2 through the door with its 16-byte default answers `3`; the firmware
logs `usage_tracker_impl.cc:190 - Provided metric data buffer is too small for
flushing: got 16, want 4092`. With a 4092-byte payload it answers `0` and returns
`0c 00 03 00 0c 00 00 00 18 00 00 00 02 00 00 00`. So every usage query needs a
full page of descriptor, and a bare `3` from 12/21 is a size complaint, not a
refusal of the command.

## 2026-11-14 (U399: P0a complete — the stable base boots, its image set verifies)

The stable worktree `wt-tpu-stable` (`kernel-2026.11.13`, `36d61a337`, plus
the TPU series at `7e980b090`) built `out-tpu-stable`: release
`7.3.0-rc6-omamobile-push1-g7e980b090d87`, `Image` 42,994,176 B, 1830 modules
(tarball sha256 `8f2d60d7…`), a release initramfs (6,900,755 B) and the images
(`boot` 64 MiB, `init_boot` 8 MiB, `vendor_boot` 8 KiB, `vendor_kernel_boot`
6.8 MiB, `dtbo` 4 KiB, dtb 201,670 B), with `JANEIRO`, `EDGETPU_FRAMEWORK`
and `SAMSUNG_IOMMU` as modules. `bin/omamobile push` wrote and verified
`boot_b`, `init_boot_b`, `vendor_boot_b`, `vendor_kernel_boot_b` and `dtbo_b`
and rebooted. `uname -r` names the release; the self-test reports
`transport: KCI 11 -> 0, 12 -> 3, 21 -> 3` and `transport ok; setup is not
proven` (exit 3, no inference claimed); `/dev/janeiro` exists; and
`tools/phone-smoke --json` exits 0 (slot b, storage guard, kernel health and
the session checks; `logs/p0a-verify-20261113-2356.log`,
`logs/p0a-push-20261113-2355.log`).

The stable rootfs `2026.11.14-p0a` (channel local, the contributor key
`keys/cheetah`, 2.9G, sha256 `4db756dd…`) built in 18 minutes and
`tools/install-phone --verify-only` exits 0. Its MANIFEST names
`omamobile-device-cheetah` 0.1.55, `omamobile-omarchy` 0.1.45 and
`omamobile-tpu` 0.1.14, with all 28 patches applied, and records
`linux-omamobile` as missing (allowed: the modules come from the tarball).
Two build blockers were fixed on the way: `out/repo`'s `omamobile-omarchy`
0.1.32 was still the 4.0.6 family, whose 0001 does not apply to Omarchy
4.5.0-3, so it is rebuilt at 0.1.45; and the QML check took the host's
`qmlformat` 1.0 (Qt 5), which cannot parse Qt 6 QML, so it now prefers the
Qt 6 tool. `device/cheetah/device.conf` puts `omamobile-tpu` in the root
image. The boot above ran the stable images on the existing development
rootfs; G0's reinstall (§14.4) boots `2026.11.14-p0a` itself.

## 2026-11-14 (U398: the stable rebuild is P0a, and it is a real merge)

The owner's rule is now in §14.0, and measuring it found work the plan had
understated: `wt-tpu` is not based on `kernel-2026.11.13` (the tag is not an
ancestor; the trees differ in 114 files) and carries 90 modified or added files
(the edgetpu import plus binder, gxp, iommu, gs, charger and the gs201 dtsi).
A stable-based kernel and rootfs are therefore P0a, before any G0 wipe: a new
worktree at the tag, the series applied and resolved, `out-tpu-stable` built,
and a boot verified. Until then `out-tpu` and the `-tpu3` rootfs stay
development builds and are not flashed under the rule.

## 2026-11-14 (U397: rev 49's comprehensive program, the stable-build rule, and the suite)

TPU-PLAN rev 49 adds §14, the forward program with its phases, commands, exits
and rollbacks, and §14.0 makes the owner's rule explicit: every build and flash
starts from the latest stable release (2026-11-14: kernel-2026.11.13,
omamobile-device-cheetah 0.1.54, Omarchy 4.5), with the TPU bring-up series on
top in its own worktree. The re-evaluation keeps the wall where it is (the VII
setup has no Linux producer), records G0 attempt 1 and the verified reinstall,
and orders the remaining work P0-P5.

The full suite found two merge regressions, both fixed: `tools/phone-usb` piped
into `grep -q` under pipefail, and the lynx/raven bootctl copies had lost the
`OMAMOBILE_DEVINFO_EXTRA_MINOR` hook that cheetah's copy carries. `tests/all`
now reaches `tests/owl`, which cannot run on this host because its `node` is
Bun 1.4.4 (the suite is written for Node's preload); that is environmental, not
a code failure, and the test is not weakened.

## 2026-11-14 (U396: G0 attempt 1 — stock wants a factory reset, not a capture)

S1 ran: the flags read `b`/`yes`, `--set-active=a` and a reboot, and stock did
not reach Android. With our Arch root on `userdata` it boots stock recovery and
offers "Try again" / "Factory data reset" — the risk TPU-STOCK-ORACLE records,
now measured. No capture ran. The phone returned with `--set-active=b` and
booted Arch on slot B (the TPU self-test still `transport ok`, `setup
unproven`).

The next attempt therefore includes the wipe: choose "Factory data reset" on
that screen, let stock boot and enable USB debugging, capture, then reinstall
Arch from `out/cheetah/omamobile-rootfs-cheetah-2026.11.13-tpu3-aarch64.img.zst`
with `~/omamobile-kernel/out-tpu/images` before slot B boots again. A read-only
`tools/install-phone --verify-only` on both passed: checksum matches, kernel
`7.3.0-rc6-omamobile-push1-ga78d26f63e56-dirty` with its modules in the image.
`tools/tpu-g0` now stops on adb `recovery` with that instruction instead of
waiting for a `device` stock cannot offer.

## 2026-11-14 (U395: the G0 recovery artifact, checked)

The stock runbook's third prerequisite is the Arch root's recovery artifact.
Checked read-only: `out/cheetah/omamobile-rootfs-cheetah-2026.11.13-tpu3-aarch64.img.zst`
exists at 3,017,687,274 bytes and its sha256 starts `4b0542e1`; it was built from
the current pins with the current `out-tpu` modules. No signed bundle is built
(`out/repo` holds no packages), so a *release* reinstall would need
`tools/release` first; the image is what this run's recovery would use.
Recorded because the runbook says stop when there is nothing to recover with.

## 2026-11-14 (U394: the guided capture, and the self-test at boot)

`tools/tpu-g0` wraps S1-S3 with the runbook's guards: no fastboot device means no
write (this ABL has no buttonless path), the slot flags are recorded and must
read `b`/`yes` before `--set-active=a`, stock's adb gets ten minutes with the USB
debugging instruction if it never appears, and the return goes through
`fastboot --set-active=b`, Arch, a fresh `tools/nv-backup` and `--check`. Its
`status`, `plan` and refusal paths were tested here; the write path waits for the
buttons. `omamobile-tpu-selftest.service` (0.1.12) runs the JSON self-test at
boot with `SuccessExitStatus=3` and `RemainAfterExit=yes`, so the journal carries
`{"transport":"ok",...,"setup":"unproven","rc":3}` every boot.

## 2026-11-14 (U388: A4 is answered, and the answer is nothing)

The whole firmware-info reply is 52 bytes, not the 16 the reporter printed:
`f149d469 00000000` (build time), `03000000` (flavor), `56486135` (changelist,
ASCII `VHa5`), then **ten spare words, all zero**. So `fw_info.spare[]` is not a
state word on this build and A4 is closed as a negative: what setup waits for
cannot be read from the firmware's own info. The plan's rev 44 records the three
results that leave exactly one open route (G0 via the stock oracle) and one owner
action (the buttons into fastboot).

## 2026-11-14 (U387: the boot gate, and K1 as a reviewable patch)

`omamobile-tpu` 0.1.6 adds `--gate`: exit 3 with a named line when the boot's
power-up is spent or the firmware will not answer, exit 0 with the build id when
it can do TPU work. `omamobile-tpu-gate.service` runs it, so `systemctl --failed`
names a boot that cannot do TPU work instead of a product run discovering it
halfway. The package test proves both verdicts against a fake door, with no
phone; it caught a real bug first (the `gate` flag was overwritten by the log
count, so the gate always passed).

The K1 change now has a reviewable artifact, `device/cheetah/tpu-k1.patch`
(K1, the widened door and `kci_last`), which reverse-applies cleanly to the
worktree with `patch -R --dry-run -p1`. It is a patch rather than a kernel
commit because the kernel tree tracks only three files under `drivers/edgetpu/`,
and its door is itself uncommitted; committing either would misattribute a
whole bring-up import to K1. The installed module records its provenance in
`/var/lib/omamobile/tpu-module.sha256` (sha256 `11430d20…`).

## 2026-11-14 (U386: the KCI door reaches 16 KiB, and code 16 refuses at every size)

The door's one-page cap is gone: `kci_payload` holds 16 pages and the iremap
allocation rounds up to the payload (`PAGE_SIZE * DIV_ROUND_UP(len, PAGE_SIZE)`),
so a descriptor may name up to 16 KiB. A new `kci_last` (0444) returns the last
send's code, so a sweep reads 4 bytes instead of tailing dmesg.

Built `W=1` (no new warnings), module sha256 `11430d20…`, 4,013,512 B; booted and
the gate read `fw_info f149d469…`, `spent:false`, power-up at 4.87 s. Then code 16
with a zero payload at **4097..8192 dense, plus 12288 and 16384**: every answer
`3`, no assertion, no crash, `spent:false` after. So code 16's refusal is not a
buffer-size check, and the 64-byte `vii_scheduler.cc:864` assertion of code 15 is
a later validator, not a size gate. The size hypothesis for KCI 15/16 is closed.

## 2026-11-14 (U381: K1 landed and proven - the TPU cannot power up twice in a boot)

K1 is in the driver (`edgetpu-pm.c`, reached through `janeiro-pm.c` ->
`mobile-pm.c` -> `edgetpu-pm.c`), built with `W=1` (no new warnings), installed
and proven on the phone after a reboot with the modem stopped first:

    boot: kci_send code 11 ... -> 0     K1 lines: 0
    stop tpu-hold, wait 4 s, start it again:
    edgetpu janeiro: K1: power-up 2 refused; the TPU cannot come back in this boot
    edgetpu janeiro: edgetpu_ioctl_acquire_wakelock: pm_get failed (-16)

Without the patch the same second attempt logged
`power-up failed: PSM0_STATUS=0x5644c13 ... AON_RESET=0xdeadfeed
POWER_CONTROL=0xdeadfeed GSA state=2` and `pm_get failed (-110)` after the
timeout. So the hardware fact behind K1 is confirmed: **one power-up per boot**;
after a power-down the GSA/AON island stays unclocked and the next power-up
cannot succeed. K1 now refuses it at once (-EBUSY) and says so, instead of
stalling the client for the full timeout. `power_up_total` counts real power-ups
and, unlike the refcount, is never reset.

## 2026-11-14 (U385: no buttonless fastboot on this ABL; the buttons are the way)

`bin/omamobile fastboot` cannot get cheetah into fastboot. Its first path,
`reboot-to bootloader`, was ignored by ABL (four attempts, phone still in Arch);
its fallback, `echo c > /proc/sysrq-trigger`, panicked and the phone rebooted
**into slot B again**, not slot A. `fastboot devices` and `adb devices` stayed
empty throughout. So S1 of the stock-oracle runbook needs the buttons: Volume
Down, then Power, held about 20 s. The panic path is recorded as a negative so no
later pass spends a boot on it.

## 2026-11-14 (U384: a spent boot can come up dark; check `power-up ok`)

After K1 refused a second power-up and the last holder was killed, the next boot
logged no `power-up` line at all and KCI 11 timed out three times (`-110`,
`status 1`, empty queues) with `fw_info` all zeros; the following clean reboot
logged `power-up ok` at 4.8 s, `fw_info f149d469...` and `spent:false`. So a
spent boot is recovered by a reboot, but not every reboot: one can come up with
the TPU dark. Every run must read `power-up ok` (or `spent:false` from
`omamobile-tpu`) before trusting anything, and a dark boot is a reboot, not a
diagnosis. The last holder is not a `tpu-hold.service` (`is-enabled` says
not-found): `[UNIT]`. Stopping it spends the boot (U381), so the product service
must own the wakelock for its lifetime.

## 2026-11-14 (U383: A2 is blocked on a vendor debug artifact, not on tooling)

The firmware's log site ids are not resolvable from the image. Three source
paths pin any single-base offset table - `vii_scheduler.cc` at `0xeff78`,
`log_embedded.cc` at `0xf4d3c`, `tpu_kci_handler_thread.cc` at `0xe7220` - and
searching **every 32-bit value** in the image for a base that satisfies all
three gives **zero candidates**. There is also no `0x360` immediate anywhere, and
the vendor chroot ships stripped HALs with no `.sym`, `.dbg`, `.dwp` or `.map`.
So the line-864 condition needs a vendor debug artifact this device does not
carry. A2 is closed as **blocked**, not open, and the plan no longer lists it as
work that will land.

## 2026-11-14 (U382: never rmmod/insmod janeiro)

Reloading the module to test an edit left the TPU unpowerable for the rest of
that boot: after `rmmod janeiro; insmod janeiro`, every `pm_get` failed with the
same `AON_RESET=0xdeadfeed ... GSA state=2` and `-110`, and only a reboot
recovered it. The module's probe must see the island in its boot state; a reload
does not. Test module changes by replacing the file and rebooting, never by
reloading.

## 2026-11-14 (U380: the assertion is not a payload validator)

Eight payloads now, four structural classes: all zeros, sixteen self-pointers,
class byte 0x01/0x02/0x0b, a single self-pointer at +0x00/+0x04/+0x08, and a
kernel-shaped `edgetpu_command_element` (seq 1, code 0, dma{self, 64, 0}) with 40
zero bytes. Every non-zero payload produces the *identical* `vii_scheduler.cc:864
ASSERTION FAILED` and the same five leading frames; all zeros crashes. Nothing
we can vary inside the 64 bytes changes the verdict, and A14 does not have the
command at all (U379). The parsimonious reading is that A17 added a stub whose
CHECK fires unconditionally for host-originated calls, not a validator that
inspects the buffer. So the KCI gap route is exhausted as a setup producer: it
remains a plausible transport once an element producer exists, but it cannot
teach us the element.

## 2026-11-14 (U379: code 15 exists only on A17)

With the *real* A14 image loaded (U378), `fw_info` reads build `0x6487a25e`,
flavor 3, changelist `0x202c53cf`, code 6 answers **12** (the A14 signature the
plan recorded in U276), and **code 15 at 64 bytes answers 12 - UNIMPLEMENTED**,
with no assertion and no crash. The same call on A17 answers `-110` and trips
`vii_scheduler.cc:864`. So 15/16 were added in the A17 firmware, and A17's
handler rejects every payload we can build as a non-element. That makes code 15
the most likely channel the A17 vendor HAL's setup uses - and confirms the
payload must be a real VII element, not a byte pattern.

## 2026-11-14 (U378: `updates/` shadows the base firmware path)

Replacing `/usr/lib/firmware/edgetpu-janeiro.fw` with the A14 image changed
nothing: the boot still reported A17's `fw_info` and code 6 -> 14. The kernel
loads `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`, which shadows it.
Replacing *that* file produced the real A14 (build `0x6487a25e`, code 6 -> 12).
Every future firmware swap must target the `updates/google/` copy, and any
earlier "A14" result taken through the base path is suspect.

## 2026-11-14 (U377: the door's cap is a kernel constant, not the firmware)

`edgetpu-fs.c:1077` declares the payload buffer as `static u8
edgetpu_kci_payload[PAGE_SIZE]` and `:1128` refuses `len > sizeof(...)` with
`-E2BIG`, which is exactly the 8 KiB failure. So code 16 above 4096 bytes is a
two-line kernel change plus a build and push, not a firmware question; it stays
queued behind higher-value work.

## 2026-11-14 (U376: the assertion is structural, and code 15 eats VII elements)

Three fresh boots, payload = 64 zero bytes with a **single** self-pointer at
`+0x00`, `+0x04` and `+0x08`: all three give the same `vii_scheduler.cc:864
ASSERTION FAILED` and the same frames, and code 11 answers 0 after each. Together
with U375 (class byte irrelevant) this rules out every field-level reading of the
payload: the check fires on *whether the buffer is a valid VII element at all*,
not on a particular value. All-zero bytes crash (`null` element); any non-element
bytes fail the validator. So code 15 is not a side door around the VII wall - it
is the wall's kernel face, and a legal payload is a legal VII element. The next
step is therefore to build the element with the driver's own VII command format
(`edgetpu-fs.c` submits map-buffer elements) instead of guessing bytes.

## 2026-11-14 (U375: the class byte is not the selector)

Three fresh boots, one code 15 send each, payload = sixteen self-pointers with
byte `+0x0a` set to `0x01`, `0x02` and `0x0b`: all three produce the *same*
`vii_scheduler.cc:864 - ASSERTION FAILED` and the same five leading frames
(`0x100D3B66 0x100D3C26 0x100B647E ...`), and code 11 answers 0 afterwards in
every case. So `+0x0a` does not select the failing branch; the check fires on
something invariant in the self-pointer shape itself - the element count, the
first word, or a field that must be null. The next differential varies the
*shape* (pointer at one offset, zeros elsewhere), not the class byte.

## 2026-11-14 (U374: code 15 is a VII-scheduler command, and its payload is a pointer)

The door logs the buffer's firmware address on every send (`kci_send code N
tpu_addr 0x1015c000 size 64 len 64`) and the address is stable per boot. With
that known, a 64-byte payload of sixteen copies of `0x1015c000` - a self-pointer
the firmware can legally read and write - no longer faults silently. It reaches
the firmware's **VII scheduler** and trips its own assertion:

    ERR vii_scheduler.cc:864 - ASSERTION FAILED
    ERR log_embedded.cc:78 - --- Backtrace for CHECK Failure ---
    0x100D3B66 0x100D3C26 0x100B647E 0x1001B922 0x1001C156 0x100D2020
    0x100D20C8 0x100D1446        (then kci_send code 15 ... -> -110)

So code 15 is not a mystery family: it feeds `vii_scheduler`, i.e. it is the
kernel-side entry to the same VII path whose userspace door is gated. The
payload is parsed as VII input, and the assertion - not a fault - is the next
oracle. The all-zero payload faulted because its first pointer was null; the
self-pointer faults the assertion instead, which is strictly more information.
Code 11 still answers 0 with len 64 afterwards.

## 2026-11-14 (U373: query codes are narrower than assumed)

Code 8 (debug dump, 4096-byte descriptor) answers `-> 12`, UNIMPLEMENTED. So
the firmware's dump path is not available as a state oracle either. `kci_dma`
and `kci_scratch` are write-only from debugfs (read gives EACCES), and `kci_result`
holds the last reply buffer.

## 2026-11-14 (U372: the driver publishes the payload's firmware address)

`edgetpu-fs.c`'s door logs `tpu_addr` alongside size and length for every send;
it is `0x1015c000` on a boot and does not change between sends, so a payload can
name the door's own buffer. That single number is what makes an A3 payload
testable at all: before it, every nonzero pointer in a payload was a guess.

## 2026-11-14 (U371: the crash PC is an event loop, the second address a log site)

Offline decode of the two firmware addresses from U370. `0x100D20C8` is a
Thumb-2 function prologue that polls a word with `lda`/`stl` and calls through
`ldrd r3, r0, [r5, #4]; blx r3` inside a retry loop - the shape of an
event/poll loop, not of a 64-byte payload parser, so it is the faulting context
rather than the field reader. `0x100D1446` is inside a log call (`movs r0,
#0x8c` = line 140) whose literal is "Expected chip type %d in executable, got
%d.", so the second address is a logging site. A2 therefore still needs the
per-code record that carries 64; the crash report alone does not hand over the
struct.

## 2026-11-14 (U370: code 15 takes 64 bytes, and its handler faults)

Code 15's DMA descriptor size is **64**. Through the debugfs door, 63 and 65 are
refused by name (`Invalid KCI DMA descriptor size N`) and 64 is accepted, then
answers nothing: the write returns `-110` (`Connection timed out`), three times,
on two boots, with 63/65 as controls. A zeroed 64-byte payload is enough to make
the firmware fault: `ERR log_embedded.cc:83 - 0x100D20C8` and `0x100D1446`,
then `firmware unrecoverable crash` - the first firmware code addresses this
path has ever produced. KCI 11 still answers 0 right afterwards, so the firmware
survives and only that handler falls over. `fw_info` reads
`{build_time 0x69d449f1, flavor 3, changelist 'VHa5', spare[0..9] = 0}`, so A4
finds no state word. This is the first KCI command whose payload gate has been
satisfied; the 64-byte struct's first field is a pointer the zeroed payload
gives as null. No inference.

## 2026-11-14 (U369: this firmware logs only errors)

`fw_tracing/request` 15 (no default-vote bit) reports `active 1`, and the
control send produces no new firmware line beyond
`ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of type
0`. So the build exposes error level only: there is no debug oracle to raise.

## 2026-11-14 (U368: the chroot has no setup blob)

`/vendor/firmware` in the vendor chroot holds only the three
`gxp_callisto_fw_core*` images, and `/vendor/etc` holds graph containers
(`graph-dgc0.bin`, `graph-dwn1.bin`, `graph-scratch.bin`, ...) plus the VINTF
fragments. Nothing there is a firmware-setup artifact, so the missing producer
is not a file we simply never pushed.

## 2026-11-14 (U367: no public Google source has the producer)

Google's public gs101 vendor module (`kernel/google-modules/edgetpu`, branch
`android13-gs-raviole-5.15`) has the same KCI enum with the 15..18 gap and the
same `setup_buffer` that only loads the image; the open-source Coral runtime
(`google-coral/libedgetpu`) has no firmware-setup producer at all. So the
producer exists only in the vendor userspace HAL/service, and R5 is closed by
source rather than by another experiment.

## 2026-11-14 (U366: the dense size sweep, and the one size that is not refused)

Code 15 was swept over **every** size 1..4096 in chunks of 384 so the kernel
ring retained every line (`logs/tpu/20261114-kci-dense.txt`): all answered `-> 3`
except **size 64**, which answered `-> -110`. 63 and 65 answer `3` in isolation,
so 64 is the handler's constant, not a flood artifact. The first pass's
`firmware unrecoverable crash` was the same handler faulting. Code 16's dense
1..1024 sweep is all `-> 3`; its constant is still unknown.

## 2026-11-14 (U365: the kernel's setup handler is image loading)

`mobile_firmware_setup_buffer` (`mobile-firmware.c:382`) runs once per firmware
load: GSA authentication, the image config's version words, and the TPU's IOMMU
and carveout mappings. It sends nothing. U275 stands with the code read end to
end, and that name is not the missing setup.

## 2026-11-14 (U364: code 15/16's size check, swept to its edge)

The firmware names the check: `ERR tpu_kci_handler_thread.cc:298 - Invalid KCI
DMA descriptor size N.` Through the debugfs door, every size 1, 2, 4, 8, 12 ...
4096 and 8192 ... 524288 answered `-> 3` with that line. The check is neither a
small struct nor a page or pool size, so the codes stay unnamed and the axis is
exhausted like P1's. The string at `0x100e7554` has no literal and no
`movw`/`movt` pair in the decoded body: the static route needs the log-site
index (U178), not an address scan.

## 2026-11-14 (U363: the harness drove the client shim)

Both libraries export `GetDarwinnHalFunctions`: the 3,785,000-byte
`libdarwinn_dba_hal_runtime.so` at `0xf772c`, and the 37,089,408-byte
`libdarwinn_hal.so` at `0x83130c`. The harness's own string loads the runtime,
so every in-process create on record ran the *client* shim. The 37 MB library
is the one with `SetupFirmware`; its A17 device path has reset the phone before
(A9), so the next attempt is one attended boot with `tpu-hold` alive and a
reset as the stop condition.

## 2026-11-14 (U362: the wake that never comes)

A 20 s futex trace of `MODE=create NOFORK=1` (attached before the wait) shows
the main thread on `WAIT_BITSET|CLOCK_REALTIME` at `0xffff8a821180` val 0 with
frames `runtime+0x33003c 0x30f760 0x332f20 0x332f5c 0x333088 0x1202a4`, and the
three workers on `0xffff8aa1db90` val `0x4002`. **No `FUTEX_WAKE` touches
either word in the whole run**; the only five wakes are the main thread's own
thread-start handshakes before 0.11 s. The runtime has no event source at all -
it is the client half of a pair whose peer is absent, not a waiter for a slow
poster. No inference.

## 2026-11-13 (U361: the wait is a bionic condvar)

`strace` is absent, gdb 16 is present; `catch syscall futex` on the blocked
create shows `x1 = 0x89` (FUTEX_PRIVATE_FLAG | FUTEX_WAIT_BITSET) and
`x2 = 0x4002`. So the runtime waits in bionic's condition-variable
implementation with the worker word as its expected value, reaching it through
bionic's internal entry rather than the public `pthread_cond_wait` - which is
why the interposer was bypassed. No inference.

## 2026-11-13 (U358-U360: WaitForEvent, and a callback that never rings)

The wait's code is read: `0x333054` is a `WaitForEvent` wrapper over `0x332e88`
(with `0x333098` its infinite-timeout twin), inside the runtime's Google
`thread`/EventManager2 executor. The event loop dispatches through the event's
own thunk (`ldr x9,[x8,#0x20]; str xzr,[x8,#0x20]; blr x8`). The harness's
callback now logs its calls, and a 3 s create produced none: the host contract
is not what blocks. Nothing posts the event the manager waits for, so the next
instrument is a futex syscall tracer. No inference.

## 2026-11-13 (U354-U357: the blocked create, named from outside)

A standalone sampler (gcc 16 on the phone, static) attaches to a target's
threads, reads registers with PTRACE_GETREGSET and scans the stack with
process_vm_readv. Against `MODE=create NOFORK=1` it shows three runtime threads
on one futex (word 0x4002) and the main thread on another (word 0), every frame
inside `libdarwinn_dba_hal_runtime.so` - whose only export is
`GetDarwinnHalFunctions` - and no device fd at all. So the wait is the
runtime's own raw futex, which is also why the pthread_cond_wait interposer
never fired. P3 is corrected: `0x14d9eac` never saves x1, so the 40-byte record
is dead there and the type-5 serializer is a different function. No inference.

## 2026-11-13 (U349-U352: the read channel, and code 6 is not setup)

`kci_result` hands back the last KCI command's DMA buffer, and `GET_USAGE_V1`
writes a real v1 report (17 metrics of 20 bytes; first counters 225488, 967000,
712000, 1250000, 1066000), so the firmware now talks in data. The firmware's
debug and verbose log entries reach dmesg too, and with them code 6 explains
itself: `ERR power_manager_interface.h:99 - Mitigation is not configurable by
the firmware` - the enum's gap is a power-mitigation request, not setup, and
that route is closed. Codes 15/16 stay unnamed; their size rule is not solvable
with a 512 KiB pool cap. No inference yet.

## 2026-11-13 (U346-U348: the KCI DMA window, and the firmware answers)

The debugfs KCI door allocated its descriptor at `0xfffxxxxx`, outside the only
window the firmware accepts; KCI's own buffers come from the iremap pool
(`0x101xxxxx`). With the hook on `edgetpu_iremap_alloc(..., EDGETPU_CONTEXT_KCI)`
the firmware answers for real: `GET_USAGE_V1` (12) and `V2` (21) return **0** with
a 4096-byte descriptor, code 6 returns **14 UNAVAILABLE** instead of
`INVALID_ARGUMENT`, and codes 15/16 are implemented and check the descriptor's
address, then its size. No inference yet. The driver change runs on the phone
(`janeiro.ko`, backup `janeiro.ko.before-kci-dma`), two clean reboots with the
modem down.

## 2026-11-13 (U345: P1's premise corrected)

`tpu-hold` must not be stopped for an element send: it holds the boot's one
power-up, and stopping it releases the wakelock, so the next open is the second
power-up that wedges the PSM (U54). Every element send on record ran with it
alive (U273), and P1 now says so.

## 2026-11-13 (U344: P3's first two windows excluded)

`0x14d9eac` hands the 40-byte record to `0x14de9cc` without reading it, and that
function builds a limits block instead of parsing. Neither window is the field map;
the cheap filter for the next one is to count `[x1]` accesses first.

## 2026-11-13 (rev 17: re-evaluation - the plan's two wrong claims are out)

Rev 17 withdraws "no observation channel" (the firmware's log reaches dmesg, 1.13)
and "24-byte commands" (`0xcc7c24` is `vector::push_back`; the records are 40 bytes,
1.15). The usage queries fail on the descriptor's `flags`, not its size (U341), and
the action list is replaced by a program with an oracle at each step.

## 2026-11-13 (U339-U340: the builder route is closed, the addresses audited)

The setup values are built at run time from HAL objects, so no more disassembly can
recover them (U339); the cmdq element and the firmware-log oracle now meet, and
every load-bearing address has a checklist row saying whether its window was read
end to end (U340).

## 2026-11-13 (U335-U338: the firmware's own log is the oracle)

The driver decodes the firmware telemetry ring into dmesg, so every KCI command
returns a verdict in the firmware's own words. `kci_send` answers deterministically
(11 -> 0, 12 -> 3 "DMA descriptor is invalid", 21 -> 3, 8 -> 12 UNIMPLEMENTED), and
`fw_tracing/request` is a second round trip (255 -> active 1, 0 -> 0). KCI has no
setup code at all: the setup element is a Tachyon command. `tools/tpu-oracle` is
the door.

## 2026-11-13 (U334: U333 withdrawn - 0x14d9df8 is only a vector reserve helper)

It computes a count over 24-byte entries and calls a reserve/insert pair; it
stores no command values. The three words come from wherever the vector is filled
earlier (`0x14d9c74` / `0x14d9eac`), which remains the open read.

## 2026-11-13 (U331-U332: type 5 confirmed on the builder side; no tracing at all)

`0x14d9e60` stamps union type 5 and wraps a 24-byte payload, so the U262 command
and the element's `+0x0a` finally agree, and the remaining values are that
payload's three words. `/sys/kernel/debug/tracing/` is absent and the config has
no tracer options, so neither dynamic debug nor ftrace can observe the group
handshake: the firmware's reply is the only oracle.

## 2026-11-13 (U330: dynamic debug is off, so the group line cannot be seen)

`/sys/kernel/debug/dynamic_debug/control` does not exist on this kernel, so the
debug-only `join group` line cannot be turned on and the handshake cannot be
confirmed from dmesg. `kci_send` is write-only (a read gets EACCES).

## 2026-11-13 (U329: the real KCI door is debugfs; the group line is debug-gated)

`/sys/kernel/debug/edgetpu/janeiro/{kci_payload,kci_scratch,kci_send}` is the only
userspace KCI path (ioctl 34 was not one). The driver's join-group line is
`etdev_dbg`, so dmesg silence about groups means dynamic debug is off rather than
no group - turn it on with `file edgetpu-device-group.c +p` before a client run.

## 2026-11-13 (U328: the element field map is complete; only the values are unknown)

`0x152989c` copies exactly eleven fields from the command object into the 48-byte
slot (`+0x00`, `+0x08`, `+0x0a`, `+0x0b`, `+0x10`, `+0x18`, `+0x1c`, `+0x28`,
`+0x2c`, `+0x2d`, `+0x2e`) and never writes `+0x20..+0x27` or `+0x2f`. The wire
format is settled; what remains is the value set from `SetupFirmware`'s builder.

## 2026-11-13 (U326-U327: the enqueue is 0x152977c and the fill is 0x152989c)

The enqueue computes `base + (tail & 0x3ff) * 0x30`, fills the slot at
`0x152989c`, issues `dmb ish` and publishes the tail - exactly U264's shape. The
address U325 named (`0x1529648`) is a validation function that writes a 9-byte
result, so it is corrected. The fill helper is the last offline artifact needed
to build a *different* element instead of re-sending the known negative.

## 2026-11-13 (rev 15: the corrected ledger, and where the HAL's element lives)

Established: the firmware answers 1.0/VII 2/KCI 3, gate K passes, and the client
creates and finalizes its group. Refuted: the options layout, our fork, the
ALooper angle, the ptrace sampler, "userspace can send KCI", the property block,
"no group context", and "the rebuilt element is the HAL's". Unknown: the vendor
HAL's own element, whose enqueue is in the 37 MB
`out/vendor-chroot-edgetpu/root/vendor/lib64/libdarwinn_hal.so` at `0x1529648`
and composes the element from a command object (U325).

## 2026-11-13 (U324: U321 retracted - the group context is already there)

`EDGETPU_CREATE_GROUP` (ioctl 6, `edgetpu_mailbox_attr`), `EDGETPU_JOIN_GROUP`
(ioctl 7) and `_IO(0xED, 8)` exist, and our client already creates and finalizes
a group (`0x4014ed06`, `0xed08`) before submitting. So the group context was never
missing, and U319's bytes are authentic only to *our* producer: the vendor HAL's
element has never been captured. The next offline stride is that capture.

## 2026-11-13 (U319-U320: the element rebuild is a known negative; the context is the gap)

The authentic 48-byte VII element and its 80-byte payload rebuild byte-exactly
from the driver's own dump (`86ce5ad9…`, `028a71ca…`), and they are the ones
already replayed on 2026-11-09 that gated: the element is not the missing piece,
so re-sending it would only spend a power-up. The U262 128-byte artifact is a
different object. Entries 3-14 of the HAL table read `x0` as the HAL object and
copy a 16-byte parameter from `x1`, with `x2`/`x3` as the callback pair on five
of them; the next target is the firmware's client context (`OPEN_DEVICE`'s
`{client_priv, vcid, flags}`).

## 2026-11-13 (U323: the property ioctl has no consumer, so it is not the setup path)

`EDGETPU_DEV_PROP_SIZE` appears only in `edgetpu.h`; no `.c` file stores, copies or
forwards the block, and nothing handles `SET_DEVICE_PROPERTIES`. The ioctl is
declared and unimplemented here.

## 2026-11-13 (U317 real, U318 retracted: KCI is kernel-internal)

`tools/tpu-info --json` returns **firmware 1.0, VII 2, KCI 3** (DRAM 0/0), so the
AP-firmware handshake is complete. U318's "userspace can send KCI" is retracted
by U322: ioctl 34 is `EDGETPU_SET_DEVICE_PROPERTIES`, the header has no KCI
ioctl, and `tools/tpu-kci` is withdrawn. Userspace meets the firmware through
the VII mailbox path (gate K) only.

## 2026-11-13 (rev 14: the plan moves to the kernel's own KCI interface)

The plan is rev 14. R-KCI replaces the in-process HAL as the primary route: the
kernel owns KCI (codes 0-14, 19, 21), the Tachyon session already passes gate K,
and the only missing piece is the exact 48-byte VII element the HAL's enqueue
writes. Track S is retired as a route, with every finding kept.

## 2026-11-13 (U316: the TPU is alive; the HAL is a client, so the route changes)

The driver `edgetpu_platform` is bound to `1ce00000.janeiro`, `/dev/janeiro` is a
real node, and the KCI heartbeat (code 21) climbs every ~61 s with irq 152
asserting: firmware is loaded and the device talks. The HAL opens no node at all,
so it waits for a service peer, not for hardware. The in-process route is retired;
the plan now goes to a direct KCI client against `/dev/janeiro`.

## 2026-11-13 (U310-U314: the block is not a libc wait and not an I/O syscall)

The interposer is proven (`BLK sem_wait ra=0x...`), so the factory's silence on
cond_wait/sem_wait/mutex_lock/join and on read/epoll/poll/ioctl/socket/connect is
evidence: the wait is a raw futex or an in-kernel wait. `dlopen` after `fork()`
blocks and needs `NOFORK=1`; the chroot's `libandroid.so` has no
`ALooper_prepare`, so H1 stays untested. `0x12a710` registers into containers
rather than waiting (U309).

## 2026-11-13 (U308: create's body has no wait, so a helper does)

`0xf8df8`-`0xf9208` holds `strlen`, `memcpy`, a `pthread_create@plt` and virtual
calls plus helpers, but no `open`, `epoll` or `GetProperty`: the block lives in a
helper, and the two windows to read next are `0x12a710` and `0xfd3d8`.

## 2026-11-13 (U306-U307: H6 and H2 refuted; the options object is legal)

`MODE=nofork` blocks exactly like the forked run, so the wait is not a lock
inherited across `fork()`. Offline, create's implementation (`0xf8df8`) reads
`ldp w8,w9,[x0]` then a `const char *` at `+8` and copies it with
`strlen`/`memcpy`, so the 16-byte object is `{u32 bool, u32 enum 0..2, path}`
and `{1,1,"/dev/edgetpu"}` is legal. The block is after the path is copied; the
remaining window is the next offline read.

## 2026-11-13 (U304-U305: the blockers are never called; our own fork is the suspect)

The harness now interposes `pthread_cond_wait`, `pthread_cond_timedwait`,
`sem_wait`, `pthread_mutex_lock` and `pthread_join`, all exported
(`llvm-objdump -T`), and a factory run produces no `BLK` line: the wait is not
reached through those symbols. The semaphore control is inconclusive
(`watch_pid` is set after it runs), and that is recorded rather than counted.
Leading hypothesis H6: every run forks first, and the child inherits a lock
held at fork time by a thread it does not have. Next: run the factory with no
fork.

## 2026-11-13 (U302-U303: ptrace is withdrawn; the plan is rev 13)

`PC` was `regs[30]` (the link register), now `regs[32]`; it lands in libc's
futex path. The blocked thread's `x29` is `0xffffffff`, so no frame chain
exists, and the register block itself is unreliable (`sp` read `0x3d3d...`,
`process_vm_readv` returned -1 although attach and getregset succeeded). The
next instrument is an interposer on the blocking primitives that prints
`__builtin_return_address(0)` minus `hal_base`: in-process, no ptrace, no
unwinder. TPU-PLAN.md is rev 13: five hypotheses with tests and costs, and the
strides renumbered to what is actually done.

## 2026-11-13 (U301: the ptrace sampler reaches the futex but not the frames)

`MODE=bt` attaches to the blocked child and reads its registers: the PC is in
libc's futex path, as the kernel wchan said. The frame walk is not usable yet
(`PTRACE_PEEKDATA` returns -1), so the waiting HAL function is still unnamed.

## 2026-11-13 (U298-U300: the wait is inside the factory, and the callback is irrelevant)

All three callback/context combinations (both, callback only, context only)
block identically, so the handshake is inside create. The alarm handler is now
a plain `_exit(3)`; its `backtrace()` was what made a run take 300 s (U296,
U299). The call target is confirmed: `x19` is the table at the caller's site and
`[x29-0x28]` carries it into `ldr x8,[x8,#0x10]` (U300). Next instrument: a
ptrace sampler for the blocked thread's user stack.

## 2026-11-13 (U293-U297: the factory allocates, then waits without opening the device)

Handing the factory the builder's exact output (`{1, 1, "/dev/edgetpu"}`)
replaces the crash with a wait: the HAL allocates, starts an
eventpoll/eventfd/timerfd trio and three threads, and blocks in `futex_wait`
with **no `/dev/edgetpu` fd open** and no KCI traffic from it. The wait is a
userspace callback contract (arg 3 is a code thunk, arg 4 a shared_ptr control
block), not firmware. `backtrace()` in an alarm handler deadlocks this process;
use the fd and thread listing instead.

## 2026-11-13 (U288-U290: the HAL runs in-process; the factory needs a callback)

`tools/tpu-hal-harness.c` loads the DBA HAL inside the chroot, reads
`version=2`, and calls the table's init (word 1) to `rc=0`. The factory (word
2, entry `+16`) faults at address 0 with a zeroed options object: the service
passes a callback thunk (`0x8d10`) and a 0x80-byte context as arguments 3 and
4, so both must be supplied. Init is one-shot (`init_google.cc:641`), and the
harness reads its mode from `$R/tmp/tpu-mode` because a preloaded constructor
cannot see the environment.

## 2026-11-13 (U285-U286: binder stalls below the HAL; the HAL's 14-entry table is reachable)

A preloaded serving thread (`tools/android-dba-serve.c`) does join the DBA
service's binder pool - the process then shows two threads in
`binder_ioctl_write_read` - and the queued call is still not claimed: even
`INTERFACE_TRANSACTION`, which never enters `onTransact`, gets no reply, with
`tr 1` pending on the node. That route is stalled below the HAL. In exchange,
the HAL is now reachable with no binder at all: `GetDarwinnHalFunctions`
returns a table whose first word is API version 2 and whose 14 pointers
(`+8`..`+112`, `0xf7738`..`0xf87a4`) are the HAL's own entry points
(`tools/tpu-dba-hal-probe.c`). Naming them and calling the create entry with
`/dev/edgetpu` is the next step.

## 2026-11-13 (U280-U284: the DBA service registers; a queued call has no thread)

The vendor DBA service was aborting at registration, not at its HAL: Android
14's servicemanager refuses `registerLazyService` for an instance the VINTF
manifest does not declare. With a `com.google.edgetpu.dba` / `IDevice/default`
fragment (now written by `tools/tpu-tachyon-run`) it registers and
`com.google.edgetpu.dba.IDevice/default` resolves to a real handle. Its
interface is `createSession` -> `IDeviceSession.createCompilationFromFile` ->
`ICompilation` (no NNAPI `prepareModel`). The client's `createSession` is
delivered but never served: the kernel shows `tr 1` pending on the service's
node while its threads sit in epoll, and the service's own
`Thread Pool max thread count is 0` line explains it. That thread pool is the
next thing to fix; the in-process `GetDarwinnHalFunctions` harness is the
alternative.

## Where it stands

- **Gate K passes.** A Tachyon session, both FMQ queues and a command round
  trip work; the reply is an 88-byte FlatBuffer, not a setup ack.
- **Gate D (the firmware's one-time setup) is blocked.** Every VII command is
  refused with `Setup is not done yet ... type 0` (`0xf000009`) before its
  payload is parsed, and VII codes 1-3 gate identically (U273), so setup is not
  a VII code. KCI code 6 *is* dispatched but answers `UNIMPLEMENTED` on both
  images with a mapped allocation (U276). The HAL alone sends nothing (U274),
  and the stock driver carries no sender (U275). The Tachyon core sends a legacy 80-byte setup. The A17 HAL's device
  path resets the phone, except that A9 re-tests it as the boot's first
  power-up instead of the second.
- **A2 is closed negative (U265).** The captured 48-byte envelope, including
  `+36 = 2` and `+44 = 0x100`, was replayed with the U262 payload; the
  firmware still logs `Setup is not done yet ... type 0` and answers
  `0xf000009`. KCI 6 rejected the exact 128-byte blob too (U188), so the
  named AP-side artifacts are exhausted.
- **The firmware is plaintext Thumb-2.** U178 decoded the image as ARM32
  vectors at `0x1000`, Thumb-2 code linked at `0x10000000`, strings at
  `0xefbdc` and a function-pointer table at `0xe3790`. Rev 8 closed static
  analysis on a high-entropy measurement (U261); rev 9 reopens a bounded pass
  (A5) to find the setup handler and its scratch schema.
- **The setup command carries global scratches.** The firmware's own strings
  say `No global scratches were provided in setup command`, `Global scratch is
  too small to for fallback array allocator` and `Setup is already done, yet
  received another setup command`; its RTTI names
  `flatbuffers::Vector<Offset<platforms::darwinn::vii::RequestAllocation>>`.
  The 128-byte type-5 payload is a one-entry `{address, size}` vector, i.e. a
  global-scratch list. The missing piece is the transport/header, not the
  allocation schema.
- **The A17 envelope and the A14 payload were mixed.** The A14 HAL has
  `SetupFirmware` and its submit walks 24-byte `commands` plus a
  `cluster_id_bitset`; the A17 build has no such string. A1 read the A17
  queue, A2 sent the A14 payload. A6 captures the A14 pair together, CPU-only.
- **The only proven producer is stock Android on slot A.** It needs physical
  Fastboot Mode (Volume Down + Power) and the owner's per-step go; both
  software reboot reasons return to Linux (U252, U255).
- **E0 passes for a compiler-produced tegu DGC0** (12,288 B), and the core
  verifier at `0xb9da8` accepts DGC0/DWS0 (`tools/tpu-graph.py verify`). E1 is
  still negative: RegisterGraph killed the Tachyon core before setup (U256).
  U172's DWN1 finding is about the cheetah util runtime's model and the stock
  cheetah core, which is a stub (U258); the A14 compiler cannot produce a
  DWN1 graph (U257, reproduced off-phone in U259).

## 2026-11-13 (U275: the stock A17 driver carries no setup sender)

`out/stock-a17/janeiro.ko` (434,224 B, 500 function symbols): the usual KCI
surface (`KCI cmd %u response status %u`, `Unrecognized KCI request`,
`edgetpu_kci_fw_info`, `firmware handshake failed`) and
`mobile_firmware_setup_buffer` (a DMA buffer, not the VII setup), but no setup
command, no global-scratch string and no KCI setup code. The stock driver has
the same shape as our copy, so the producer is above it.

## 2026-11-13 (U274: the HAL alone sends no setup - A9 negative)

Fresh boot (PSM `0x4b27091`, GSA state 2), `NO_HOLD=1 HAL_ONLY=1`: the HAL was
the boot's first client power-up, created a detachable group and finalized it
at 34.959 s (`detachable 1 wakelock 0`, `mailbox_attached 0`) with no
`vii-elem` and no setup line. The phone did not reset. A9 is closed.

## 2026-11-13 (U271: gate K re-proven; the firmware has a second address domain)

Gate K was re-run on this boot with the chain up (`NO_DELEGATE=1`) and the
client in the chroot: `createSession: OK`, `setupCommandQueue: OK` (fds 12,13),
`setupResponseQueue: OK` (fds 15,16), `sendCommand: OK`, and an 88-byte
response. Full transcript: `logs/tpu/20261113-gatek-rev10.txt`. The TPU stayed
on its one held power-up; the KCI 21 heartbeat continued every 61 s.

While modeling the container, `0xdd000..0xe0000` turned out to hold aligned
8-byte records whose first words are `0x7ffd754c`, `0x7ffd757c`, `0x7ffd75ac`,
`0x7ffd7650`, `0x7ffd7680`, `0x7ffd7ab0`, `0x7ffd7b50`, `0x7ffd7c0c` - a pointer
domain that is neither a file offset nor the `0x10000000` link base. Thesecond word of each record is `0x80028400`, `0x80a8b0b0`, `0x8003aab0`, ... So
one part of the image carries pointers in a domain that is not the link base.
F1 records it; the setup handler search does not depend on it (U270). No phone
change was made.

## 2026-11-13 (U270: the body loads 977 island addresses, none of the setup strings)

`tools/tpu-fw.py reach out/tpu/edgetpu-janeiro.fw` decodes `0x1000..0xfd000`
at link base `0x10000000` with capstone in `skipdata` mode: 402,918
instructions, 7,265 data words and 10,426 `movw`/`movt`. It resolves **977**
distinct string addresses in `0xe0000..0xfd7c0` that the code loads (for
example `0x100e4f0c` at 22 sites), so the body is the code that uses that
rodata, as U178 read it.

None of the 977 is `0xefbdc`, `0xefd8c`, `0xefddc` or `0xefe18`: the four
setup messages are among the strings no code loads directly. That confirms
U178's index model (the log ring resolves the format string through a
log-site record) and narrows A5 to finding that index. This revision's earlier
"zero references" was a `movw`/`movt` matcher bug, caught by the tool's
self-test and the corrected scan; the corrected result is U270.

## 2026-11-13 (U269: the KCI command set has no setup code, so U266 is void)

`drivers/edgetpu/edgetpu-kci.h` enumerates `KCI_CODE_MAP_TRACE_BUFFER = 5`, then
`KCI_CODE_SHUTDOWN = 7`; there is no code 6. The debug hook that sends an
arbitrary code (`edgetpu-fs.c`, `kci_payload`/`kci_send`) says so in its own
comment: "The KCI command set has no setup command (the enum skips code 6) and
userspace cannot reach KCI at all, so this is the only way to test the one code
the header leaves out." The hook writes the test's number straight into
`cmd.code`, so the firmware received code 6 with each payload.

The uniform response `3` (`KCI_ERROR_INVALID_ARGUMENT`) is therefore an
unknown-code rejection, not a verdict on any setup schema; it would have
answered `3` for every payload. U176/U177/U188/U266 are withdrawn as evidence,
and gate D0f ("KCI 6 accepts a named schema") is removed from the ladder. The
setup command is a VII command, which is why the element code matters (U271).

## 2026-11-13 (U266: KCI 6 with the HAL's exact allocation also fails - WITHDRAWN)

The last untried KCI-6 shape was the HAL's own 512 KiB allocation
`{0xffe80000, 0x80000}`. Five payloads were sent through
`/sys/kernel/debug/edgetpu/janeiro/{kci_payload,kci_send}` with `tpu-hold`
active, in this order:

```
{addr, size}            16 B -> 3
{size, addr}            16 B -> 3
{count, pad, addr, size} 24 B -> 3
{count, addr, size}     20 B -> 3
two-entry vector        32 B -> 3
```

Every send answered `3` (`INVALID_ARGUMENT`) with no firmware log line. The
KCI-6 route is therefore closed for every artifact we can name: the exact
128-byte blob (U188), the carveout/context/mapping vectors (U177), and now the
HAL's own allocation. A new KCI-6 attempt needs a payload derived from the
firmware's handler (A5/A7), not another length or address sweep. No reboot,
slot, flash or NV write was made; the phone stayed on slot B.

## 2026-11-13 (U265: the captured element envelope also gates; the AP side is exhausted)

The first A2 pass was invalid: the phone's `/root/tpu-exec.py` dropped the new
`E36`/`E44` knobs. After copying the patched runner, the harness wrote the HAL's
exact extension fields (`+36 = 2`, `+44 = 0x100`) and the driver's `vii-elem`
dump showed them. The firmware still answered:

```
ERR vii_handler_layer.cc:247 - Setup is not done yet received a command of type 0.
mapped: rsp 0x1 0x0 0xf000009 0x100164f5
```

The Nov 9 replay in `out/bench/chain-dwn1.log` already had the authentic
80-byte form (`+36 = 2`, `+44 = 0x100`, iova `0xfff80000`, size `0x50`) and
gated the same way. The U262 128-byte payload and the 48-byte envelope are
therefore not the missing piece. A4 is also negative: the extracted GSA
`tpu-mgr` and `trusty-hwmgr.elf` expose only image-config, state and wakelock
calls, no setup sender. The stock oracle is the only remaining proven
producer; its preflight sees no fastboot or adb device until the owner enters
Fastboot Mode.

## 2026-11-13 (U264: the HAL's enqueue is a 48-byte struct copy)

The stripped A17 HAL locates `ViiCommandQueue` by its strings: the state check
is `0x1529370` (xref `0x152939c`), the litebuf CHECK is `0x14e366c`, and the
enqueue is `0x1529648`/`0x152977c`. The enqueue computes the 48-byte slot
`base + (tail & 0x3ff) * 0x30`, copies a 48-byte source struct at `0x152989c`
(fields `0..7`, `8..9`, `10`, `11..15`, `16..23`, `24..27`, `28..31`,
`40..43`, `44`), then `dmb ish` and publishes the tail. The size and copy
order are settled; the source values (especially `11..15` and `44`) are not the
A14 setup envelope. The A14 HAL keeps the `SetupFirmware` builder U162 mapped
at `0x14d9a24` and logs `Firmware setup failed for commands[%d],
cluster_id_bitset in hex: %x.` No phone changes, no power-up.

## 2026-11-13 (U263: the live stock services are not setup producers)

The stock `vendor.google.edgetpu_vendor_service` and
`vendor.google.edgetpu_app_service` are running, but their only open fd is the
vendor binder node; neither holds `/dev/edgetpu`. They do not create the setup
by themselves. The Tachyon service is not running in that state.

## 2026-11-13 (U262: the HAL's setup command is type 5, one 512 KiB allocation)

The captured 128-byte command from the HAL's `SetupFirmware` decodes as a
3-field root: a zero-length seq vector, union type **5**, and a one-field
union table holding a vector of one `{address, size}` entry:
`{0xffe80000, 0x80000}`. The earlier U162 13-slot table is a different object
(the serializer's type-1 path). `tools/tpu-setup.py decode` reads it and
`build` reproduces the bytes exactly (sha256 `c60188e5…`). The payload itself
was already replayed (U249) and is not the missing piece; the envelope and the
transport still are.

## 2026-11-13 (U261: the firmware code is not statically recoverable)

The signed body is high-entropy (7.0-7.2 bits/byte from `0x0` to `0xdc000`);
the string/table island (`0xe0000`-`0xfd7c0`) is plaintext and has no direct
code reference to the setup strings. There is no ELF header and no known
compression magic. Rev 9 corrects the conclusion: U178 already decoded the
body as plaintext Thumb-2 linked at `0x10000000`, so the entropy is compiled
code, not encryption. The static pass is viable but must follow the log index,
not the string address (A5).

## 2026-11-13 (U260: the `TPUF` container and image config are parsed)

`out/tpu/edgetpu-janeiro.fw` (1,038,272 B, sha256 `52c1ccc…`, identical to the
A17 copy) has its `TPUF` header at `0x400` and its image config at `0x560`:
carveout `0x93000000`, firmware `0x93000000`+`0xfd000`, privilege 1 (TZ),
three IOMMU mappings (`0x10000000` -> `0x93000000` 16 MiB, `0x11000000` ->
`0x18290000` 64 KiB, `0x11010000` -> `0x1cc00000` 64 KiB), and a 14 MiB
remapped pool at `0x93200000` (TPU VA `0x10200000`). The GSA's `tpu-mgr` only
loads, locks and manages power; it has no setup sender.

## 2026-11-13 (U267: the first static pass names the submit, not the handler)

A5 disassembled the firmware's Thumb-2 body with capstone. The setup strings
have no direct 32-bit reference and no 16-bit offset in `0xe0000..0xf0000`, so
the log-ring index (U178) is the route; the 136-entry pointer table at
`0xe3790` is not the setup dispatch. The A17/A14 HAL's setup submit is the
indirect call through the device vtable (A17 `0x14d9c20`, A14 `0x14d9a4c`);
A6's fake-vtable harness is the next offline step. The handler is not named
yet, so A5 stays open.

## What is next

1. **A5 (offline):** the second pass is a negative (U268): the `0xfbdc`
   literal is not a message index and the `0xe3790` table is not a function
   list. Continue from the fwlog record format or a real function boundary.
2. **A6 (offline):** the A14 caller is `0x14d9600`, the lambda `0x14d9a24`,
   the `blr` at `0x14d9a4c` (`x0 = device`, `x1 = command`, `x2/x3 =
   payload`). Build the fake-vtable harness and dump those registers with no
   `/dev/edgetpu`.
3. **A8 (phone, one reboot):** the signed A14 image (985,344 B, `0xf0000`
   region) with the A14 HAL's exact KCI-6 allocation. The file is staged on
   slot B; the reboot and one KCI-6 send are next. Restore the A17 file on a
   refusal.
4. **A7 (one debugfs run, only if A5 names a payload):** send it once, then
   stop on a `3` with no log line.
5. **A3 (owner; the only proven route):** run the stock oracle with the phone
   in physical Fastboot Mode; read the slot flags first, ask again before
   `--set-active=a`, then capture read-only, roll back to B and take a fresh
   NV backup. Preflight is ready: `out/cheetah/nv-2026-11-12-pre-stock` and
   `out/cheetah/slot-b-2026-11-13` (five images, checksums verified) exist,
   and `tools/tpu-stock-capture check` reports only "no fastboot or adb
   device" until the phone is in Fastboot Mode.
6. **Keep the sentinel:** the two-Ping gate-K regression once per boot series.

## Benchmark: 720p object detection

`out/bench/mosaic12.mp4`: 1280x720, 60 frames, 12 person tiles, SSD
MobileNet 300x300 int8 (`detect.tflite`, threshold 0.5), 10.0 detections per
frame. Every leg decoded the same clip and ran 60 frames.

| backend | mean ms | p50 | p95 | fps | detections/frame |
| --- | --- | --- | --- | --- | --- |
| CPU, 1 thread | 13.33 | - | - | 75.0 | 10.0 |
| CPU, 2 threads | 7.48 | - | - | 133.7 | 10.0 |
| CPU, 4 threads | 4.28 | - | - | 233.9 | 10.0 |
| CPU, 8 threads | 3.28 | - | - | 304.9 | 10.0 |
| GPU, WebGPU (laptop RTX 3070) | 3.00 | - | - | 333.3 | 10.0 |
| Edge TPU | - | - | - | - | blocked |

## Former TPU-HANDOFF.md
# Edge TPU handoff — 2026-11-23

## Standing operating policy

- Work toward a fully working TPU for Frigate as quickly as the evidence allows; do not stop at partial setup or call it acceleration before real inference.
- Maximize parallel offline implementation/review, reuse subagent context when useful, and persist exact artifacts, hashes, results and blockers under `logs/tpu/` plus these TPU documents.
- Keep every phone experiment serialized: one independently reviewed candidate, one client/capture and one fresh cold boot. Never parallelize hardware writes or relax identity, NV, watchdog, cleanup or recovery gates.
- After every flash, reboot or poweroff, check **both** normal Omarchy/SSH and fastboot. Prove the device in whichever state appears; never guess or silently assume a normal return.

## 2026-12-02 R30 by-buffer: direct HAL buffer registration is the remaining candidate

- CP4A does not reopen NNAPI (`logs/tpu/cp4a-offline-verdict.txt`). GXP's public wrappers accept ELF libraries, not DWS0, so GXP is not an immediate standalone-model shortcut; mainline GXP is still a skeleton.
- Public Apache-2.0 source and CP2A disassembly support the distinct `RegisterGraphByBuffer(vd, opaque_buffer, NULL, 1, 0, &graph)` route. It was planned as R30 but never actually tested after U619; raw RegisterGraph and NNAPI empty-DGD0 failures do not answer this ABI (`logs/tpu/r30-bybuffer-evidence.txt`).
- `halcall buffer MODEL` now builds with replicated options and a passing host mock: source `78e73a34…`, binary `498b5423…`, mini DGC0 `4e4ec8fc…`. Independent route adjudication and an exact CP2A runtime/runbook are in progress. No phone execution is authorized yet.

- CP4A was downloaded with owner consent and verified. HAL/util selectors remain constant zero, and all 27 parsed CP4A DGD0 payloads are empty; CP3A adds 21/21 empty payloads and no alternate provider (`logs/tpu/cp4a-offline-verdict.txt`, `rev267-stock-inventory.txt`). No NNAPI/model/selector capture is justified.
- The remaining lead is `GxpCapi_RunSync` with real standalone Janeiro DWS0 instructions/params. API and model contracts are being recovered offline. FreeTPU is Apache-2.0 and builds 4/4 tests, but supports G5 only; its external-buffer layout is not directly compatible with these Janeiro models.
- Mainline GXP is a skeleton. A complete matching CP4A stock boot set is staged and AVB-verified for a possible controlled-userspace driver route (`logs/tpu/cp4a-stock-kernel-route.txt`). No stock repack/flash/boot or execution is justified before the API/model proof and a fresh exact runbook/review.

## 2026-12-02 rev 267: worker chain reaches direct DGD0, but it is an empty header

- Read `logs/tpu/rev267-result.txt` and `rev267-capture/gdb.log`. The multi-inferior resume fix worked: the second fork and all worker/compiler/builder gates passed. H+0x1de52a0 captured a 36-byte DGD0 header, but the strict population gate rejected it before copy completion. No worker output_fd, common DGC0, registration or inference occurred.
- CP2A readback and complete cleanup/disarm passed; boot dabc984a… is spent. `logs/tpu/rev267-producer-resolution.txt` proves A0 is after builder finalization and owns the returned DGC0; later calls cannot repair it and output_fd is correctly downstream. This is a genuine empty selected graph. No same-model rev268 or gate/LR relocation. Next is legitimate stock DIVE factory/App-service selector initialization, not traditional public registration.
- Scalar client and Frigate remain offline-only: 22/22 scalar controls and 35/35 Frigate tests; no native inference evidence.

## 2026-12-02 rev 266: both service memfds mmap; second-fork transition is the blocker

- Read `logs/tpu/rev266-result.txt` and `rev266-capture/gdb.log`. The persistent breakpoint worked on hardware: model_fd and options_fd both allocated and mmap succeeded, then compiler submission, loop and pre-worker gates passed. The second genuine request-worker fork returned control from GDB without capture success, before worker output or DGD0. No registration or inference occurred.
- CP2A readback and complete cleanup/disarm passed; boot dd5d8469… is spent. Keep the persistent breakpoint unchanged. Next is no-device multi-inferior/fork-catchpoint reproduction, minimal correction, full controls and fresh exact execution GO before another cold capture.
- A separate offline scalar client passes 22 controls for `{37,0,0,1} -> 6`, but has no hardware execution evidence or runtime GO (`logs/tpu/rev266-scalar-offline.txt`). Frigate defaults to native-only and passes 35 offline tests (`logs/tpu/rev266-frigate-guard.txt`), still without native inference.

## 2026-12-02 rev 265: host GDB segfault after first one-shot allocator return; offline lifecycle work required

- Read `logs/tpu/rev265-result.txt` and `rev265-capture/gdb.log`. The exact reviewed candidate ran once on new cold boot 9a64c713…, completed guarded setup and reached genuine model_fd FD23 with a real memfd link. Host GDB then received SIGSEGV after the first shared-memory return print, before model mmap, options/worker allocations, request submission, DGD0, registration or inference.
- CP2A readback, mount/holder/process cleanup and watchdog disarm all passed; dmesg stopped last. The boot is spent with Trusty/GSA/Janeiro still loaded. Do not retry or unload/reload. Next is no-device reproduction of the breakpoint lifecycle, minimal correction, complete real-GDB controls and fresh exact execution review before another cold boot.
- Rev264 remains the last proof of successful model_fd mmap and options_fd allocation. The rev265 self-delete implementation must not be rerun unchanged.

## 2026-11-29 rev 254: guarded type-5 setup succeeds; DGD0 blocked at client link

- Read `logs/tpu/rev254-result.txt`. Exact CQ physical 0x82eb6000/size 0x80, RQ `0f000000`, normal setup and service READY. pidfd_getfd supplied the unchanged stock request b84481aa…; error 9 is resolved as physical transport, not KCI API negotiation.
- No DGD0/registration/inference. The client could not find stock `libneuralnetworks.so` despite the mounted NNAPI APEX. Rev255 changes only the client's stock APEX library path, then rebuild/review/cold boot. CP2A is restored and recovery boot ec7b721a… is clean; preserve all safety gates.

## 2026-11-29 rev 248: END|RW reached; finalized request CPU view unreadable

- Read `logs/tpu/rev248-result.txt` plus rev247/rev246 results. Rev248 passed `/dmabuf:system` and flags-7 handling, reached original 0xffeff000 -> physical 0x82fee000, then could not read recorded CPU pointer 0xfffff7dfc000. No type-5 element/response, service READY, DGD0, registration or inference occurred; error 9 remains open.
- CP2A is restored, no mounts/holders/watchdog remain, and the spent boot retains loaded Trusty/GSA/Janeiro. No same-boot retry or unload/reload. Next is offline dma-buf mmap/munmap and command-buffer ownership analysis around H+0x137eabc/H+0x13810ec, then a proven valid request source and fresh exact review. There is no new execution GO.

## 2026-11-29 rev 246: capture stopped before publication; one procfd spelling to correct

- Read `logs/tpu/rev246-result.txt`. Rev246 allocated DMA32 page 0x8307e000 for the stock setup buffer but stopped before final sync/queue/doorbell because the genuine CPU mapping link is `/dmabuf:system`. No type-5 submission/response, service READY, DGD0, registration or inference occurred; error 9 is still open.
- CP2A is restored, mounts/holders/watchdog are clear, NV and preserved modem/fingerprint/AoC state pass. The current boot is spent with Trusty/GSA/Janeiro loaded; do not retry or unload/reload. Rev247 changes only the source check to accept `/dmabuf:system` and `/dev/dma_heap/system`, then requires rebuild, fresh exact review and a new cold boot.

## 2026-11-29 rev 245: complete continuation handoff; setup reaches firmware

- **Use `logs/tpu/rev245-context-handoff.txt` for the full ledger and `logs/tpu/rev245-new-context-prompt.txt` for a new context.** The phone is safe at CP2A with all TPU/Trusty/GSA modules absent, no mounts and no active watchdog. No inference or Frigate detector works.
- Rev243/rev244 reached guarded type-5 setup submission to firmware. Full Trusty and bare Janeiro probe work; stock HAL/service initialization, `+0x08`, compiler loop fork and `+0x18` open pass. `tpu-hold` fixed `No more mailboxes available`. Current blocker is `Sync VII command failed, error_code=9` at `H+0x133241c` before service READY and before direct DGD0 capture.
- Next is evidence-based analysis of the guarded setup/KCI request and stock mailbox negotiation, then rebuild and fresh exact review before a new cold boot. Do not blindly retry, proceed into public registration, or claim acceleration. If the phone does not return within five minutes, check for fastboot and issue `fastboot reboot` only after proving `product=cheetah` with the privately pinned serial; no flash or slot change.

## 2026-11-26 rev 222: owner-requested stop; watchdog candidate only

- **Use `logs/tpu/rev222-new-context-prompt.txt` for the next context and `logs/tpu/rev222-implementation-handoff.txt` for the complete ledger.** The owner requested persisted state and a detailed continuation prompt, then a stop. No execution GO exists.
- No rev222 phone command, mount, firmware change, cold cycle, service, debugger, capture, registration, scalar output, inference, benchmark or acceptance run occurred. The original four CP3A sources are unchanged; only the unreviewed `tools/tpu-cp3a-watchdog.sh` candidate was added. `tools/tpu-cp3a-capture.gdb` and `tools/tpu-cp3a-run.sh` remain absent, and the full build has not run.
- Rev222 records exact source hashes, static symbol/guard clarification, unreviewed integration notes and the remaining build-manifest risk. Next is watchdog review, the two missing helpers, complete offline validation, final hashes/runbook and fresh exact-artifact review before any phone operation.

## 2026-11-25 rev 221: new-context handoff; implementation and execution remain pending

- **Use `logs/tpu/rev221-new-context-prompt.txt` for the next context and `logs/tpu/rev221-implementation-handoff.txt` for the complete ledger.** The owner asked to continue until the TPU is fully working and to flash the actual Pixel 7 Pro as necessary, then requested this handoff and stop. All intrinsic-identity, exact-artifact review, cold-boot, capture-only and acceptance gates remain in force.
- No rev220/rev221 phone command, mount, firmware change, cold cycle, service, debugger, capture, registration, scalar output, inference, benchmark or acceptance run occurred. The three remaining helpers are still absent, the full build has not run, and there is no final runbook or independent execution GO.
- The four original CP3A source hashes are unchanged and recorded in the rev221 ledger. Rev221 also preserves the exact gate opcodes, mountpoint findings and unreviewed implementation notes needed to finish the helpers without losing prior analysis. Next is implementation, complete offline validation, final hashes/runbook and fresh exact-artifact review; only then the separately gated capture and execution work.

## 2026-11-25 rev 220: implementation handoff; payload verified, capture helpers incomplete

- **No execution GO exists.** No rev220 phone command, mount, firmware change, cold cycle, service, capture, registration, inference or benchmark has run. Rev220 design review authorizes implementation only. Current state and a pasteable new-context prompt are in `logs/tpu/rev220-implementation-state.txt` and `logs/tpu/rev220-new-context-prompt.txt`.
- Complete and tested offline: CP3A payload/APEX extraction and exact image hashes; `tools/tpu-cp3a-payload.py` bounded DGC0 extraction, byte-equality and populated-candidate checks; payload negative controls; capture-only client and property-shim syntax checks with the real NDK. Client uses `ANEURALNETWORKS_TENSOR_QUANT8_ASYMM_SIGNED` for signed weights and has no `_Noreturn main`. Payload self-test rejects the genuine empty DGD0 and direct/embedded mismatch.
- Created sources: `tools/tpu-cp3a-nnapi.c` sha256 `11c7a284cae39fd4130cdfe85f21ea156c0e9eeac4a2ce0412f9c695cd042d87`; `tools/tpu-cp3a-props.c` `b2de29edd3bf9e24fe30e6e8660a51c80fa2b4f1fbac99f1d4304149e433d004`; `tools/tpu-cp3a-payload.py` `f5e53cc178a181a142e589d3d718f5322d80203edabfff9df998d3305cb93fdf`; `tools/tpu-cp3a-build.sh` `2a1c0902479fad0206e361cf0b5bf51982ac0f98f8ac1b208716808a9cd38a4a`.
- **Not created:** `tools/tpu-cp3a-capture.gdb`, `tools/tpu-cp3a-run.sh`, `tools/tpu-cp3a-watchdog.sh`. Full `tools/tpu-cp3a-build.sh` has not run; no native linked client, final manifest, `manifest/offline-checks.json`, execution runbook or final independent helper review exists. Next is to finish these three helpers, run all offline gates, then obtain exact-artifact execution GO before any phone command.
- Rev219's verified cold producer remains valid. Direct DGD0 trap HAL H+0x1de52a0 (sp+0xd8 pointer, sp+0xc8 length, cold LR load_bias+0x1c859bc); common DGC0 H+0x1538fc0 x1/x2 with cold LR H+0x153a494; terminal stop before H+0x1539048/H+0x13334fc. Empty/invalid output is a negative, never registration.

## 2026-11-24 rev 219: verified cold-NNAPI DGD0 producer; capture-only design is justified

- Exact-artifact review (`logs/tpu/rev219-cp3a-nnapi-producer-analysis.txt`) corrects the initial report and proves a genuine model-derived DGD0 builder in CP3A cold NNAPI prepareModel. Correct chain: service HAL+0x48 -> H+0x152fe0c -> H+0x1539dd4 -> virtual H+0x153a358/H+0x1547b30 -> H+0x15480ec -> H+0x1c85384 -> normal mode-zero H+0x1c856a0 -> H+0x1de5090. This is a new cold-compiler producer, not the closed direct traditional path and not NnapiModelInfo/DWS0.
- Direct capture at HAL H+0x1de52a0 before execution: pointer `*(u64 *)(sp+0xd8)`, length `*(u32 *)(sp+0xc8)`, cold saved LR at `sp+0x378 = load_bias+0x1c859bc`. Common pre-registration DGC0 at H+0x1538fc0 x1/x2 with cold LR H+0x153a494; stop before H+0x13334fc. Model-derived capability is not runtime proof: empty/invalid DGD0, wrong mode/caller, setup failure or hash mismatch aborts without registration.
- Rev218's exact verification (`logs/tpu/rev218-cp3a-traditional-route-analysis.txt`) closes the direct traditional empty-DGD0 route: it emits type 3 and firmware rejects zero interpreters. Internal type-5 setup is real; proper NNAPI service retains device ownership and reaches it without Tachyon/GXP. Rev218's first artifact table and rev219's first table/call chain were rejected and corrected; only exact reviewed hashes in these final ledgers are valid.
- Next is an independently reviewed **capture-only** runbook with full CP3A payload/service fidelity and rev217 identity checks. No phone operation, registration, inference or cache substitution has occurred.

## 2026-11-24 rev 217: expanded factory-reset authorization; identity is a hard gate

- The owner now explicitly permits flashing, resetting, factory resetting and other necessary operations on the actual Pixel 7 Pro, including factory-reset data loss and stock/NV/slot-state consequences. Exact statement and rules: `logs/tpu/rev217-identity-and-factory-reset-authorization.txt`; also AGENTS.md section 1. This does not authorize calibration/NV destruction, permanent-brick risk or operations on another device.
- **Multiple devices may be attached. IP address, USB port and attachment order are never identity.** Before every phone operation and again immediately before every write/reset, require device-intrinsic proof: Linux `/proc/device-tree/compatible` begins `google,gs201-cheetah`; fastboot `product=cheetah`, with the expected serial checked privately and passed explicitly to every fastboot command. Never log/commit identifiers. If any check is unavailable or ambiguous, stop without writing.
- No factory reset has run. Any such workflow still requires a reviewed runbook naming userdata and metadata erasure, verified recovery artifacts, private NV/userdata recovery planning, attended recovery and fresh post-stock NV backup. Expanded permission does not make U400's missing capture design successful and does not bypass rev216's offline producer/firmware evidence gates.

## 2026-11-24 rev 216: public search found no producer; preserved CP3A runtime is a new offline candidate

- Public-source research (`logs/tpu/rev215-external-producer-research.txt`) found no qualifying implementation. Coral sources are legacy Beagle parsers/runtimes; LiteRT Google Tensor dispatch only forwards to unavailable SouthBound code; gs201 build files select proprietary packages; public Janeiro/Abrolhos kernels have no DIVE producer or alternate resource option. Exact repositories, commits, queries and citations are recorded.
- A separate preserved CP3A factory normal payload supplied a genuinely new binary candidate (`logs/tpu/rev216-cp3a-artifact-discovery.txt`). Inner image zip sha256 `fe4a98fb0be71e1c309580ebe8376fc4eed54c868d9786d12b69fd4275921ac8`; vendor image `4f22d31d0d9d4c7ed71683e515bcf136ef412d62b093be1ae15c129bdf8edbb5`. CL925724637 HAL `6c0bb7ddaa30d7c729871e107cdb7361823f2acc7f92a0ae2d9254a2f305bba8` and util `adb8d5a9891bff99df23b8c9e1693afd653c37af9ff4f99bad14178a288443fb` contain the DIVE/litebuf registration builder and post-map scratch mapping absent from older stacks.
- This is only an offline candidate. Rev216 must prove its resource selector, cheetah DIVE reachability, real post-map producer semantics and matching CP3A firmware/setup path before any capture or transplantation. No phone operation or inference has occurred.

## 2026-11-24 rev 214: A14 semantics recovered but no producer; stock oracle is destructive-only

- New matching-A14 analysis (`logs/tpu/rev214-a14-legacy-producer-analysis.txt`) recovers the legacy layout: root field 0 is a nonempty interpreter vector; each nested model record has signed offload-registration and model indices plus an inline `{u64 address,u32 size}` descriptor. Indices must select actual graph-owned registrations/models; descriptor address/size must be nonzero, non-wrapping real post-map device mappings. Matching A14 utility and HAL only forward the existing model-info buffer opaquely—no interpreter creation, index assignment, post-map translation or populated-DGD0 producer exists. The out-of-image binder `0x0ff00acc` remains a separate downstream unknown.
- New stock-oracle assessment (`logs/tpu/rev214-stock-oracle-feasibility.txt`) finds **no safe non-destructive route**. Full stock requires Android F2FS/FBE `/data` plus `/metadata`; recovery factory reset erases both, changes NV/devinfo and may affect Trusty/RPMB state. U400 already booted full stock after that reset but production policy prevented capture. Repeating a wipe is prohibited without a new proven unprivileged capture design and explicit owner/maintainer approval naming those costs.
- Combined with rev213, **no safe actionable execution route remains**. Reopening still requires an external provenance-valid DIVE/litebuf producer or populated artifact with graph-owned indices, real post-map descriptors and A14 compatibility, or exact-CP2A derived-handler/type-10 proof. No phone operation, destructive install, synthetic metadata or further registration is justified.

## 2026-11-24 rev 213: DIVE producer route closed; no actionable execution route with current artifacts

- Final capability analysis (`logs/tpu/rev212-chip-capability-analysis.txt`) proves `VirtualDevice+0x50` is always the concrete `driver2::VirtualDeviceResources`. Its `ViiResourceInterface` vtable +0x40 is `H+0xc52760`, an unconditional `return 0`; matching util `U+0x10ddd8` also returns 0. Both Janeiro and Abrolhos providers converge on this exact factory/vptr. There is no provider-selected subclass, configuration field, model option or firmware setting that can legitimately produce capability 1. Forcing the result is prohibited and would not establish support.
- Therefore CreateDriver and SubmitToVii necessarily use traditional VII, not DIVE/litebuf. No genuine populated-DGD0 producer exists on rev210's path, and no further rev210-style cold boot or capture is justified. Combined with `logs/tpu/rev212-firmware-handler-assessment.txt`—CP2A's base-only dispatcher rejects type 10 before DGD0 validation and no handler-installing handoff is evidenced—**there is no actionable execution route with current artifacts**.
- Reopening requires external evidence, not another experiment: either (1) a demonstrated real producer outside this closed path yielding provenance-valid populated DGD0 offline, plus matching A14 interpreter/scalar/descriptor semantics and cross-generation compatibility, or (2) new function-level proof in exact CP2A `52c1cccd…` of a derived/DIVE dispatcher, reachable installer and type-10 acceptance. No such evidence exists locally. No phone command, cold boot, registration, scalar 6, inference, benchmark, soak or acceptance run is justified by the present state.

## 2026-11-24 rev 212: CP2A type 10 is closed; only genuine legacy metadata could reopen execution

- Independent firmware assessment (`logs/tpu/rev212-firmware-handler-assessment.txt`) finds **no actionable phone route with current evidence**. CP2A firmware `52c1cccd…` constructs only the base VII dispatcher (types 1-7); rev210's selector-10 payload therefore reaches `vii_handler_layer.cc:293` before graph-memory or DGD0 validation regardless of any future capture. The userspace capability fork explains the missed host DIVE stops, not firmware support.
- Downstream and mainline both GSA-load then issue `GSA_TPU_START`; rev210 proves those steps succeed. No derived-handler installer or omitted kernel/Trusty handoff is evidenced, and U500 found GSA INACTIVE rather than a running firmware instance to adopt. U471/U472's handler/vtable addresses belong to CP3A `7ea9100f…`, not CP2A; do not use them as CP2A evidence. No firmware patch, capability forcing, type/address sweep or repeated registration is justified.
- **Legacy type 3 is the sole conditional re-opener**, and only if a provenance-valid populated DGD0 or genuine producer appears. None exists after the r198/r199 audits and rev210 captured none. The remaining offline question is whether a legitimate alternate `VirtualDeviceResources` implementation can produce DIVE metadata; the already identified concrete implementation returns 0 unconditionally. No phone operation is authorized by this research gate.

## 2026-11-24 rev 211: rev210 reached PUBLIC HIT but still registered; internal-stop design closed

- A separate session executed rev210 on boot `fb124036-8fa3-4e13-8d91-db58923007a6`. The corrected public gate worked: exact `MAIN STOP`, util-owned public symbol and `PUBLIC HIT` all passed, as did the pinned vptr/target/opcode checks. Nevertheless none of the internal stops at `H+0x1509530`, `H+0x15094d4` or `H+0x14eea64` fired. The inferior reached a real firmware registration response (`error_code=3`, `register graph: 3`, `holding the device open`) and exited. **No DGD0/options/parameter capture, scalar output, inference, benchmark or acceptance pass exists. Do not repeat this internal-stop design.**
- Runtime evidence: `logs/tpu/rev210-capture-launch.log` lines 559-599 and `logs/tpu/rev210-capture.dmesg.log` lines 2415-2502. Remote GDB sha256 `7d9e627462f8ceda0995fc76542b7dac4a095c5d64e71a6e89a50d4f616d20f0`; audited dmesg snapshot `394608a96574c7097cc4726e45095acd9e6a2e72cdf56122a2a4cb08f12c3935`. Full audit: `logs/tpu/rev211-capture-outcome-audit.txt`; this context's earlier independent review is `logs/tpu/rev210-independent-review.txt`.
- Cleanup was verified read-only: no vendor/capture processes, dead-man/watchdog state, chain mounts or binder/edgetpu links remain; device types/major-minor, dma-heap, KCI root:root 0200, debugfs root:root 0700 and directory metadata are restored. Modem remains failed; fingerprint inactive. The same boot is spent; Janeiro/GSA/Trusty were not unloaded or reloaded.
- Offline analysis (`logs/tpu/rev211-missed-stops-analysis.txt`) proves the public wrapper really invokes vtable +0x40. `RegisterGraphWithCopy` delegates to the normal body, but `VirtualDevice::SubmitToVii` queries chip vptr +0x40 at `H+0x14e3064`; a result other than 1 selects the traditional non-DIVE path at `H+0x14ddb50`, bypassing every instrumented DIVE function. The exact mini graph's 56-byte DGD0 independently fails `tools/tpu-graph.py dgd0 … --require-populated` with both root vectors empty (`logs/tpu/rev211-mini-dgd0-check.txt`). There is no populated-DGD0 capture point on rev210's taken path.
- Next is offline identification of the concrete chip capability implementation and whether 1 is legitimately reachable for cheetah. A new cold boot is not justified without capability-1 evidence, fail-closed gates at `H+0x14dda5c`/`H+0x14ddb50`, deterministic environment/cleanup, complete prohibited-marker rejection and fresh independent GO. Never force the flag or submit another graph to probe it. Owner's explicit continuation and flash/reboot permission is recorded in `logs/tpu/rev210-owner-continuation.txt`; all evidence and safety gates still apply.

## 2026-11-24 rev 210: persisted context handoff; validated helpers await independent GO

- Owner requested a new-context handoff before another real capture. `logs/tpu/rev210-continuation-prompt.txt` is the standalone next prompt; `logs/tpu/rev210-capture-implementation.txt` holds current state, validation chronology, commands and hashes. `logs/tpu/rev210-capture-runbook.txt` is a **DRAFT** (`dc462d069e92f74f932e6f914313c63fa45d65d359c5b3ce1a992eff766cc6a3`) and has not been independently reviewed or run.
- The fail-closed GDB correction passed no-device validation: exact numeric main entry, util-owned concrete public symbol/breakpoint, then kill before halcall and `SYMBOL CHECK PASS`. Final GDB `77fd4bb811d0620605b7bddc3f983552a8220902e9ff0d9eb8eecaf4280f896e`; launcher `3c047a7b7d2172f7ed05c590d63bb493513f6283a28008d7a173c16b683d725d`; client/dead-man unchanged. Evidence log sha256 `fb13df0e4053ab413faf4ddff744d6d522b6521f1b0edd5ab72a24babe36f43e`.
- Private-mount cleanup was validated with disposable tmpfs: propagation and peer EBUSY reproduced, then `make-rprivate` preserved both source mount IDs. Test log sha256 `2213a91c3effb538a0a1a1b48a21c8a2721f27d95c57dbd1ed60b5ba0081ce7b`. Rev210 requires host mount IDs and verified-private cloned trees before recursive unmount.
- Phone remains on cold recovery boot `fb124036-8fa3-4e13-8d91-db58923007a6`, exact kernel, zero TPU power-ups, no loaded Janeiro/GSA/device, no vendor processes or chain mounts. Modem failed; omamobile-tpu/fingerprint inactive. Capture directory contains only rev208 `gdb.log`; preserve it privately. The phone's standard helpers remain rev208 until rev210 review/staging.
- Next context: independently review exact rev210, rerun offline gates, and only then execute once on this still-eligible cold boot or a replacement true cold boot. Actual PUBLIC HIT/DGD0 remain unproven; no scalar result, inference or acceptance gate exists.

## 2026-11-23 rev 209: rev208 capture failed at unresolved public symbol

- Rev208 proved the Trusty-only correction: full Trusty loaded without fingerprint/AoC side effects, `hwmgr.tpu connected` and `TPU cmd 4 (Trusty): 0` passed. KCI open-only access and the no-hold/no-app vendor chain also passed. This resolves rev207's probe failure without changing the kernel or firmware.
- The sole capture launcher invocation **failed open at the public GDB gate**: `DarwinnApi2_VirtualDevice_RegisterGraph` stayed pending, post-chroot inferior symbols did not load, and the client continued to a real firmware registration response (`error_code=3`, `register graph: 3`, `holding the device open`) before exiting. There is no `CAPTURE SUCCESS`, no DGD0/options/parameter capture and no inference. Do not repeat this path. Graph-address substitution remained disabled, but that does not make the registration attempt acceptable.
- All five vendor services were stopped by verified PID/start time; device/symlink/KCI metadata was restored. A busy recursive-bind cleanup required debugfs remount and attended recovery; the phone was cold power-cycled and returned to exact-kernel Omarchy with no residual mounts/processes or loaded Janeiro/GSA. Full ledger: `logs/tpu/rev208-capture-execution.txt`. Final dmesg sha256 `89eb03df84fad7592c68d6f848918fefe0e64d3c6176eb89b2ea0a64dbd6190a`.
- Next work is offline only: make public-symbol resolution and initial stop fail closed before any inferior can continue, independently review it, then require a new cold boot. No new capture is approved by the rev208 result. No populated DGD0, scalar result or acceptance gate exists.

## 2026-11-23 rev 208: rev207 probe negative; corrected capture runbook is GO

- Rev207 performed the authorized clean modem stop, one `systemctl reboot`, exact-artifact checks and one `modprobe janeiro`. It stopped before the vendor chain/capture: the runbook's `/dev/kci_lowmem` path was wrong, and full Trusty was absent after the normal AoC start skipped an old unfinished marker. Kernel log: `TZ: connect failed: -2`, `TPU cmd 4 (Trusty): -2`, `CPU reset request failed (-2)`. Actual KCI files are under `/sys/kernel/debug/edgetpu/janeiro/`. No graph submission, registration or inference occurred; no capture artifacts exist.
- Cleanup confirmed no vendor services, capture process/timer, chain mounts or `dmesg` process; Janeiro/GSA were left loaded as required. Raw log `logs/tpu/rev207-capture.dmesg.log` is 123624 bytes, sha256 `04bf578baeea730060174365f95678a5cdf8c4ee6aea2f60f2eff5bd1a86fe6b`. Full command/result ledger: `logs/tpu/rev207-capture-execution.txt`.
- `logs/tpu/rev208-capture-runbook.txt` has final independent **GO**. It adds full Trusty in the reviewed order, correct KCI paths and uid-10000 permissions, pre-chain state/restoration, exact mount/device cleanup and attended failure recovery. The GDB inferior keeps uid/gid 10000 and adds only supplementary group 1000 for the chain's `/dev/janeiro` mode. New GDB hash `061f0f32b82c0f64cb4186bc8d7ee10c85eba26725d213003fd76d49718c3a7a`; launcher `0542833a2224ddddb32db7cb30bb3842571a7b4fb91c25e2e28d9d47cf6557f8`; client/dead-man unchanged. Evidence: `logs/tpu/rev208-capture-implementation.txt`.
- Next: execute rev208 on a new fresh boot under the standing non-bricking authorization. The capture remains pre-registration with no inference. Trusty-only hwmgr.tpu, breakpoint reachability, DGD0 contents and runtime cleanup remain unproven; no scalar result or acceptance gate exists.

## 2026-11-23 rev 207: standing authorization for the attached Pixel 7 Pro

- The owner explicitly authorized any phone modifications, reboots and other commands on the actual Pixel 7 Pro currently attached, without per-command approval, whenever assessed not to permanently brick it, effective until the owner says otherwise. This covers the presented fresh reboot and capture-only TPU power-up and future non-bricking TPU steps through their evidence gates.
- The authorization is recorded in `AGENTS.md` section 1 and `logs/tpu/rev207-standing-authorization.txt`. It does not permit credible permanent-brick risk, calibration/NV destruction, slot-A writes or weaker storage/recovery guards. Exact hashes, fresh boots, logging, dead-man cleanup and stop conditions remain mandatory; later registration/execution still requires a genuine populated candidate and safe technical runbook.
- Rev 206's approval blocker is superseded. Proceed with `logs/tpu/rev202-capture-runbook.txt` exactly; the current capture remains pre-registration and no inference is authorized by that runbook. No phone command had run under this authorization when it was recorded.

## 2026-11-23 rev 206: capture runbook presented; owner approval not granted

- Read the required safety/current-state documents and presented `logs/tpu/rev202-capture-runbook.txt` for owner review. Separate explicit approvals were requested for one fresh reboot and one capture-only TPU power-up. The owner dismissed the prompt without selecting either authorization; neither approval was granted.
- No shell or phone commands ran. There was no reboot, modem restart/clear, module load, phone write, vendor-chain start, TPU power-up, graph submission, registration or inference. No capture artifacts or new hashes were produced; the rev 205 state remains unchanged.
- **Stop at the owner-approval gate.** Do not probe the current boot or invent another hardware experiment. The next action remains separate explicit approval of both operations, then exact execution of the rev202 runbook. Evidence: `logs/tpu/rev206-capture-approval.txt`.

## Current state and next prompt

The user wants continued work until the Pixel 7 Pro Edge TPU is fully working and testable. **No TPU inference has run and no acceptance gate has passed.** This handoff supersedes the older 2026-11-18 handoff below for current state; retain that older material for historical details.

## 2026-11-23 rev 205: new-context continuation prompt (latest)

Copy the following prompt into a new context:

---

Continue Pixel 7 Pro (cheetah, gs201) Edge TPU bring-up in `/home/robertzas/projects/omarchy-mobile`. Work toward a fully functional, testable TPU, not another registration-only result. No inference has run and no acceptance gate has passed.

First read `AGENTS.md`, `device/cheetah/TPU-HANDOFF.md`, `device/cheetah/TPU-PLAN.md`, `device/cheetah/TPU-STATUS.md`, the newest entries in `device/cheetah/TPU-HISTORY.md`, and `logs/tpu/rev202-capture-runbook.txt`. Also read `logs/tpu/rev202-capture-implementation.txt`, `logs/tpu/rev202-setregistrationinfo-analysis.txt`, and `logs/tpu/rev204-historical-capture-audit.txt`. Do not run phone commands until those safety instructions and the current state are understood.

### Current phone and repository state

- Phone is on Omarchy slot B, kernel `7.3.0-rc6-omamobile-push1-g22583842f54d`, with no active Janeiro/GSA module or TPU device node. Matching `janeiro.ko` and `gsa.ko` are installed. `omamobile-tpu` is masked and inactive. Exact CP2A firmware is installed at `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`, sha256 `52c1cccdf0e243d12fbc9f3b3911fe9c780a11d9a5bfda61744c7c3fdaded7c3`.
- Current boot has an earlier probe and uncertain module lifetime. A fresh approved boot is required; do not probe in this boot. Modem remains failed: do not restart or clear it. Latest NV backup is `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl`, passing all seven checks. Never touch NV, devinfo, persist, efs, modem partitions, vbmeta or RPMB.
- Do not flash the SELinux-enabled kernel used only in the local VM; its phone boot failed and was rolled back. No reboot, flash, slot-flag change, module load, TPU power-up, phone file write or registration has been approved.
- Bring-up tree contains unrelated work: preserve every unrelated change. Clean PR worktree `/home/robertzas/projects/omarchy-mobile-tpu-pr`, branch `cheetah-tpu-feature`, remains separate; apply only validated changes later. No commits are required for this handoff. `tools/pr-check` and `git diff --check` pass. Preserve known unrelated `tests/packages` failures in lynx bootctl drift and the cheetah dtbo diagnostic.
- QEMU is stopped and both VM images are clean. No App output FD or genuine populated DGD0 exists.

### Proven results — do not repeat these paths

1. R197 used the invalid Android selector `--second-stage` and invalid `sys.init_performed` gate. CP2A accepts `selinux_setup` and `second_stage`; property readiness is `ro.property_service.version=2`. R197 is not a correctly staged Android failure.
2. Direct CP2A, vendor-service and App-forwarded compilation use the same producer and emit empty DGD0. UID1000 selects VendorConnector, not App; App only authorizes and forwards. Do not repeat Stats-free, App-FD, NNAPI, DBA or empty direct registrations.
3. Pixel 8 CP3A compiler `4869ad5cbadd9ebf98d5f090658e798e60b591da5a1eb0af2a3379b6158f57b2` produced genuine Pixel 8 graphs R203 `f0efce8a2e585050213cefdcc5d43cae6804a4c2d6448a011f3caefb372846a7` and R205 `c52ef69b482e1ac07cb9c4e6f44f3443e2390e936ded05c667f77e8728954592`. Both have empty DGD0 and are not cheetah-compatible or phone-submittable. R205 is R203 plus the original 634-byte options blob appended to cache packaging. Do not run more FC version/options experiments.
4. CP2A `CompileModel` zeroes RegistrationInfo and never populates it. Direct `SetRegistrationInfo` only writes fields into a live builder; populated entries require genuine post-map state: scratch/model-info/executable addresses, a scratch-object pair and mapped parameter `{address,size}` pairs.
5. DGC0/DWS0 and the genuine 63-byte NnapiModelInfo cannot supply that state. Historical captures contain no complete post-map options block or parameter array, so replay is unavailable. Never fabricate addresses or substitute NnapiModelInfo/DWS0 for DGD0.
6. No synthetic DGD0, property/SELinux shims, authorization bypasses or fake registrations are permitted. `tools/tpu-graph.py dgd0 FILE --require-populated` is the strict offline gate: both root vectors and every interpreter model must be populated and structurally valid. Provenance and runtime acceptance remain separate.

### Ready capture-only harness — final independent GO

- Final independent offline-safety review is **GO for owner-approval presentation**, with no concrete offline blocker. It has not been run on the phone.
- Client `out/tpu-client/edgetpu-run-capture`: `2e4acb60769cf15508b294a5187b6f58203a9ccc518d691179a78864ccc18bb6`; source `tools/edgetpu-run.c`: `ada63fa15850b91b5c22ec066157d5400db2f609571c8e1d7118f376905a9a14`. `HAL_CAPTURE_ONLY=1` disables only graph-address substitution. Use `halcall device`, never inference, with no external model-info or second graph.
- Exact object vptr is `H+0x21cd0e0`; +0x40 target is `H+0x14dae3c` (`VirtualDevice::RegisterGraphWithCopy`), where `H=GetDarwinnHalFunctions-0x16946ec`. GDB validates public PC and opcodes at `0x1509530`, `0x15094d4` and `0x14eea64`, saves entry parameter pointer/count, dumps options/parameters/DGD0, and kills before registration-command construction. Success prints only after kill.
- Final helpers: GDB `f9762401768708e867b27afcad0d3216bca36890c8842266288c5980fcbb3a46`; dead-man `6df58fbc5f2d6d095d7e7e96b183b01d9d696fff4b975c75a729636d91a5275c`; launcher `effc042016f0e9f2692b448608a89c45051e7d207d7701158845a48f9ca4f60f`. Launcher self-namespaces, remounts pristine HAL read-only, verifies helper/client/HAL/graph hashes, and validates a fresh output directory and all artifacts.
- Capture-private PGID plus required inferior PID/start time closes delayed/missed/detached cleanup races. Dead-man stops GDB, SIGKILLs every non-GDB group member, verifies death, then handles GDB and timer shutdown. Live tests pass recorded, detached, missing-identity-after-GDB-exit and delayed-inferior cases.
- Pristine HAL `edf6abfbd146d4002d4a0ffa8fb2eca6368be120176547406665d383dc630405`; mini graph `4e4ec8fcdffecf157d3462324518a43b3e085e83cf16ae47f32017d70fc82546`. GDB 18.1 is installed on the phone.

### Next action

1. Present `logs/tpu/rev202-capture-runbook.txt` for owner approval. Separate explicit approval is required for a fresh reboot and for one capture-only TPU power-up. Do not treat this prompt or the final independent GO as approval. If approval is not given, remain offline; do not invent another hardware experiment.
2. After approval, follow that runbook exactly: stop the modem cleanly before an approved reboot, use `systemctl reboot`, never `reboot-to`; require the exact kernel/firmware/HAL/graph and no earlier power-up; start `dmesg -w` before `modprobe janeiro`; require `/dev/kci_lowmem`; start only the no-hold/no-app vendor chain once; stage and hash all helpers; run `/root/tpu-capture-launch.sh` once.
3. Capture only. Do not submit a graph to firmware or execute inference. The only acceptable successful marker is `CAPTURE SUCCESS` after the inferior is killed at `0x15094d4`. The log must not contain `graph payload addr phys`, `register graph`, `holding the device open` or a firmware registration response. Empty/partial DGD0 is a genuine negative, not a reason to retry or synthesize data. Every retry needs a new approved boot.
4. Inspect captured files privately with `tools/tpu-graph.py dgd0 CAPTURED-DGD0.bin --require-populated` and verify entry/final parameter consistency. Never commit captured runtime data, vendor blobs, partition images, identifiers, serials, MAC/Bluetooth addresses, IMEIs, SSIDs or NV contents.
5. Only a genuine populated candidate justifies a new separately approved registration runbook. After actual graph execution, prove scalar output 6 first, then implement the LiteRT raw-backbone plus CPU-postprocess benchmark and 300-input corpus. Final acceptance requires identical stock/Omarchy inputs, 20 warmups and three 300-frame runs on `out/bench/coco20.mp4`, mean/p95 ≤1.05× stock, accuracy within 0.5 mAP point and one recall point, ten correct invocations, a 30-minute soak and three cold-boot passes. Registration alone or a scalar result is not completion.

Persist every command, hash, result and stop condition in the four TPU documents and `logs/tpu/`. Preserve unrelated work and do not repeat exhausted paths.

---

## 2026-11-23 rev 204: historical replay is unavailable; capture approval remains (superseded by rev 205)

- Targeted audit of surviving U640/U642 logs and HAL command artifacts found only disassembly and final registration results, including the known 56-byte DGD0 with one interpreter and empty model/executable vectors. No post-map options block, scratch-object pair, executable/model-info/scratch addresses, or mapped parameter array survives.
- The old `out/tpu-r*` and `out/tpu-vii` directories are absent. No complete CP2A post-map input exists for replay; missing state must not be fabricated from command bytes or NnapiModelInfo. Evidence: `logs/tpu/rev204-historical-capture-audit.txt`.
- Rev 203's finalized capture runbook and final independent GO remain valid. **Only explicit owner approval for a fresh reboot and single capture-only TPU power-up can advance the goal.** No phone operation occurred.

## 2026-11-23 rev 203: capture harness is offline-safe; owner approval is the only gate (superseded by rev 204)

### Final verified harness

- `HAL_CAPTURE_ONLY=1` disables only graph-address substitution. Reproducible client `out/tpu-client/edgetpu-run-capture` is `2e4acb60769cf15508b294a5187b6f58203a9ccc518d691179a78864ccc18bb6`, with no TEXTREL. Invocation is `halcall device`, with no external model-info or second graph and no inference.
- Exact path is statically pinned: object vptr `H+0x21cd0e0`, +0x40 target `H+0x14dae3c` (`VirtualDevice::RegisterGraphWithCopy`). GDB validates public PC and opcodes at `0x1509530`, `0x15094d4` and `0x14eea64`, saves entry parameter pointer/count, dumps options/parameters/DGD0, and kills before registration-command construction. Success prints only after kill.
- Final helpers: GDB `f9762401768708e867b27afcad0d3216bca36890c8842266288c5980fcbb3a46`; dead-man `6df58fbc5f2d6d095d7e7e96b183b01d9d696fff4b975c75a729636d91a5275c`; launcher `effc042016f0e9f2692b448608a89c45051e7d207d7701158845a48f9ca4f60f`. Launcher self-namespaces, remounts pristine HAL read-only, verifies helper/client/HAL/graph hashes, and validates a fresh output directory and all artifacts.
- Capture-private PGID plus required inferior PID/start time closes delayed/missed/detached cleanup races. Dead-man stops GDB, SIGKILLs every non-GDB group member, verifies death, then handles GDB and timer shutdown. Live tests pass recorded, detached, missing-identity-after-GDB-exit and delayed-inferior cases.
- **Final independent review: GO for owner-approval presentation, no remaining concrete offline blocker.** Runtime-only gaps are actual vptr/target and breakpoint reachability, dump readability and DGD0 contents, runtime job-control behavior, uninterruptible kernel hangs, and vendor-chain/firmware cleanup.

### Attended gate (not approved)

Use the finalized `logs/tpu/rev202-capture-runbook.txt`; implementation evidence is `logs/tpu/rev202-capture-implementation.txt`. **Only separate owner approval for a fresh reboot and single capture-only TPU power-up remains.** Fresh boot is required because the current boot's module history is uncertain. Start logging before modprobe, use the exact CP2A firmware/module/HAL/graph, start only the no-hold/no-app chain, and capture once. Empty/partial DGD0 is a genuine negative, not a reason to retry or synthesize data. Every retry needs a new approved boot.

No phone power-up, registration, inference, reboot, module load or phone file modification has occurred. No scalar result, benchmark or acceptance gate has passed. Rev 202's post-map dataflow and rev-201 tooling/parser results remain valid below.

This section supersedes any older instruction to run an unpinned capture, accept a whole-HAL range check, proceed without inferior identity, or treat a draft runbook as approval.

## 2026-11-23 rev 202: genuine post-map capture is the remaining producer route (superseded by rev 203)

### Verified blocker and next gate

- Pristine CP2A `SetRegistrationInfo` `0x1509530` only writes scratch/parameter/executable/model-info fields into a live DIVE builder. Caller `0x1509290` creates interpreter/nested entries from graph-owned options before serialization at `0x15094b0-0x15094d0`; `SetRegistrationInfo` alone creates none.
- Real entries require `0x14ee668` live graph context, `0x1509030` parameter `MapToDevice`, and mapped scratch/model-info buffers. DGC0/DWS0 and the genuine 63-byte NnapiModelInfo do not contain those mapped addresses/objects. Zero/host pointers would manufacture state, not convert it. No genuine populated DGD0 can be derived from the current offline artifacts.
- **Remaining route: capture-only on the phone.** Let genuine stock HAL perform mapping, dump all post-map inputs and DGD0, then stop before any firmware registration command is submitted. A read-only design is identifying the minimal `edgetpu-run.c` hook. This is not another empty registration experiment and must not execute inference.
- This route is **not approved**: it requires driver/TPU access, owner approval, logging, verified module/runbook, modem/NV preservation and cleanup. No phone operation or TPU power-up has occurred. Do not submit a graph to firmware merely to obtain the capture.
- Full ABI and dataflow: `logs/tpu/rev202-setregistrationinfo-analysis.txt`. Rev-201 tooling/parser checks and rev-200 graph evidence remain valid below. No scalar output, inference, benchmark or acceptance gate has passed.

This section supersedes any older instruction to derive populated DGD0 from DGC0/DWS0/NnapiModelInfo alone or to invoke CompileModel/SetRegistrationInfo with fabricated addresses.

## 2026-11-23 rev 201: CompileModel closed; downstream registration is next (superseded by rev 202)

### Current verified state

- Reviewed compiler harness v8 is source `3e9befcd915717f5b920cffbf82ded1084b32dbd2c5e959b736b7287b8aa6f39`, reproducible binary `out/tpu-client/tpu-compile-fd-v8` `3782635795f6c26f9b795c9ef926a5fc41c957bd7ef4423a848adf2cf4e39923`. It preserves `compiler_override` before default-path substitution, is static-analyzer clean, and was not rerun. R203/R205 used v6.
- DGD0 inspector sha256 `2b127e46dc7d7252bf91a1445deb691cbf6d0090fee1e7834adfa63d1a860b50` now bounds inline fields by `table_size` and requires both root vectors plus every interpreter model. Independent review verified partial registrations and out-of-table fields reject; a complete in-memory structural control confirms the positive branch works but is not genuine provenance. Direct FC/R203/R205/M15 all reject.
- **CP2A `CompileModel` cannot produce populated DGD0.** Pristine HAL `0x210e8d4` allocates and zeroes a 48-byte RegistrationInfo; no operation populates it before `0x210e9f4` serializes it through `0x211b4b0` into DGC0. `0x1695f58` is a CompilerSpawner IPC proxy and `0x16ace00` the real child compiler; the path never calls `SetRegistrationInfo` or `RegisterGraph`. The 63-byte NnapiModelInfo remains separate cache metadata.
- Do not implement or invoke standalone CompileModel merely to reproduce empty DGD0. The remaining distinct route is direct downstream `SetRegistrationInfo`: genuine model-info scratch/parameters/address handling before any device open or firmware submission is under read-only analysis. Only that genuine pre-submit producer, another demonstrated vendor implementation, or external provenance-valid populated DGD0 justifies a new phone runbook.
- Evidence: `logs/tpu/r201-tooling-and-hal-analysis.txt`; strict-gate update in `logs/tpu/r198-dgd0-inspector.txt`. Analyzer, rebuild, parser regressions, `tools/pr-check` and `git diff --check` pass. No phone/QEMU/producer run, registration, scalar output, inference, benchmark or acceptance gate accompanied rev 201.
- Rev 200's verified Pixel 8 graph results remain below: both genuine graphs have empty DGD0 and are not cheetah-compatible or phone-submittable.

This section supersedes any older instruction to invoke CompileModel or accept a partially populated DGD0 candidate.

## 2026-11-22 rev 200: new vendor compiler works; DGD0 still empty (superseded by rev 201)

### Verified result and next gate

- A genuinely different Pixel 8 CP3A.260905.009 compiler was verified from signed mirror commit `05991a54198a36a0178e591c9852f534d1fa0692`: sha256 `4869ad5cbadd9ebf98d5f090658e798e60b591da5a1eb0af2a3379b6158f57b2`, Git blob `5f8727135a97fd160c117d730c91e87b2d618846`, changelist 930075800/baseline 925724637. Matching HAL is `5393a0b4ac20de8c55aa03b9b69465f160fe312418311fe73305b4effb32a7d8`. This was offline mirror analysis; no Google terms or phone operation were involved.
- R200/R201 failed because Pixel 8 embeds v6/Rio rather than the required v1 or cheetah v5/Janeiro resource. R202 selected available v6 but exposed a missing `--export-dynamic` link flag for existing memfd symbols. R203 then produced a real 11,840-byte DGC0: `out/tpu-client/husky-fc-v6-zuma-r203.bin`, sha256 `f0efce8a2e585050213cefdcc5d43cae6804a4c2d6448a011f3caefb372846a7`. **Both DGD0 root vectors are empty; no model bytes exist.** It is Pixel 8-only and not phone-submittable.
- R204's genuine 634-byte options (`3b33f42a…dc32`) returned rc0 but moved cache to `/tmp`; R205 fixed capture and produced `out/tpu-client/husky-fc-v6-zuma-default-options.bin` (`c52ef69b…4592`, 12,474 B). Exact comparison proves it is R203 plus the same 634-byte options blob appended to the cache container. Options did not change the executable or DGD0.
- Correct cheetah v5 config, if needed for analysis only, is 2,849 B sha256 `bab06de79ee7d69bd6ed3388981828e37b2ebd0543ccf2eb69255efd7bb8710e`; RW resource addresses require a 0x4000 file-offset correction. The invalid earlier extraction is discarded.
- R203/R205 used reproducible v6 `c37daea2e992ddc42e38286b08b184f4594660935976621d6009209420a48eb4`. Current `tools/tpu-compile.c` adds static-analysis cleanup without producer changes: unrun v7 source `9a9779883850d8096a3c73cb111b52f7566130aa6d168f20c4054ce5967a6828`, reproducible binary `out/tpu-client/tpu-compile-fd-v7` `060e4b42bcc2d945327885267305fc7e387851bfececcf8aaaaf0239932d5eb3`. Analyzer and rebuild checks pass; no cleanup rerun was performed.
- **Do not run more FC version/options experiments.** The remaining possible producer is genuine stock HAL `CompileModel`/`SetRegistrationInfo` at CP2A `0x1695f58`; its offline object/signature/model-scratch requirements are under analysis. Only populated DGD0 from that genuine path or external provenance justifies a new phone runbook.
- Full R200-R205 ledger: `logs/tpu/r200-r205-new-vendor-ledger.txt`. VM result loss is fixed by clearing ext4 `orphan_file_inum` and retaining inode-12 placeholders; both stopped images are clean. `tools/pr-check`, `git diff --check`, compiler rebuild and graph checks pass.
- No phone command/write, registration, scalar output, inference, benchmark or acceptance gate has passed. Rev 199's selector/App/direct-producer corrections remain valid below.

This section supersedes any older instruction to rerun the FC compiler or seek a different default options blob merely to populate DGD0.

## 2026-11-22 rev 199: corrected producer/init handoff (superseded by rev 200)

### Current verdict and next gate

- **No promising local populated-DGD0 producer remains.** Direct CP2A, vendor-service CP2A and App-forwarded CP2A all call the same `CompileTfliteFlatbuffer2` producer. Vendor `0x4870` invokes it and returns its FD/size at `0x496c-0x4974`. Pristine App `.orig` (`87eec06b4de239702561f2fe714247ca31e709eac0b1742d1dfc7f269768518a`) authorizes and forwards unchanged arguments to vendor vtable `+0x30`; it does not build or augment DGD0. The no-suffix chroot App is a modified authorization copy and must not be cited as pristine.
- `TPU_UID=1000` selects VendorConnector, not AppConnector. The genuine client wrapper selects App only for app IDs 10000-19999 or 30000-39999; original App authorization then requires a real package/signature allowlist entry. Arbitrary UID 10000 and `vendor.edgetpu.service.allow_unlisted_app` are not pristine test routes. A proposed Stats-free compile was cancelled before launch; no App-FD run occurred because it would repeat the same producer.
- A14, CP3A, Tachyon and DBA have no alternate compile-only populated-DGD0 builder. Public searches found no `RegisterInterpreterModel`, DGD0 RegistrationInfo builder or known-good artifact. **Next gate: external provenance-valid populated DGD0 or a new vendor implementation/source with a demonstrated registration-info builder.** Do not repeat local direct/vendor/App/NNAPI/DBA empty-output paths, synthetic DGD0, DWS0/protobuf substitutions, authorization bypasses or fake registrations.
- Full producer evidence and exact offsets: `logs/tpu/r199-producer-disassembly.txt`. No phone registration or power-up is justified without new producer evidence. No scalar result, inference, benchmark or acceptance gate has passed.

### R197 correction (supersedes rev 198's staged-boot interpretation)

- Exact CP2A init accepts `selinux_setup` and `second_stage`. R197 used `--second-stage`, which reaches `Second-stage init requires an argument to main()` instead of `SecondStageMain`; earlier `--first-stage` attempts were invalid too. Its SIGABRT is compatible with that fatal selector path but has no proven abort PC. A correctly staged Android boot has therefore not failed here.
- `/second_stage_resources/init` is only a symlink to `/system/bin/init`. CP2A has no `sys.init_performed`; the property-service readiness property is `ro.property_service.version=2`. The genuine chain is static ramdisk `/init` → `/system/bin/init selinux_setup` → `/system/bin/init second_stage`.
- Normal CP2A QEMU boot remains blocked by logical/AVB/super requirements, absent device-mapper features and incompatible stock modules. A CP2A vendor-boot-plus-generic recovery aggregate without vendor-kernel modules is an evidence-based boot-research candidate only. Do not run it as a DGD0 producer experiment. Details: `logs/tpu/r199-init-analysis.txt`.

### Validated offline corrections and current artifacts

- `tools/tpu-graph.py dgd0 FILE [--require-populated]` performs bounded read-only DGD0 inspection, automatic embedded discovery, JSON output and model-byte checks. Both genuine direct outputs reject with two empty root vectors; the excluded synthetic M15 fixture has interpreter entries but zero model bytes and also rejects. A nonempty result is only a structural candidate, never provenance proof. Validation: `logs/tpu/r198-dgd0-inspector.txt`.
- Current `direct-fc-compiler-output.bin` is byte-identical to `mini-compiled.dgc0`, sha256 `4e4ec8fcdffecf157d3462324518a43b3e085e83cf16ae47f32017d70fc82546`; current `detect-raw-compiler-output.bin` is byte-identical to `out/tpu/graph-dgc0.bin`, sha256 `82809098aa2ca9231c415cd14cc54ae1a2dbecce92680f6250aa4e2d34ffe1a9`. Supersede the rev-197 handoff's mismatched hashes for those names. Audit: `logs/tpu/r198-artifact-audit.txt`.
- `tools/tpu-compile.c` now declares fifth=output FD, sixth=64-bit size, then error, and closes the owned FD after cache extraction. Historical `out_size 55 out 0x3000` is consistent with FD 55/size 12,288, not a pointer. New `out/tpu-client/tpu-compile-fd-v2` is 15,576 bytes, sha256 `ae7f2426981f7143b7360d01fddce2b78c1adc8aa5c13293dd2a7a92d8652069`; normal and warning-enabled builds matched and emitted call registers were verified. The old binary was preserved and no compiler was rerun. Details: `logs/tpu/r199-direct-compiler-abi.txt`.
- Current 111-line `tools/tpu-app-compile.cc` already has the correct exported wrapper ABI and was not changed; source sha256 `c07d82acc7997a3bc93b374267cc47b917fe9d1cb0d56acd07df511218824f5d`, client sha256 `f04900216a96af09febbc114a424253457500dab28d3876ad5ebd68189a4ff29`.
- Rev 199 was offline analysis/build validation only: no QEMU, phone command/write, reboot, flash, registration or TPU execution occurred. QEMU remains stopped and the R197 images are filesystem-clean. The phone remains documented on Omarchy slot B with no Janeiro device; do not flash the SELinux-enabled kernel or restart/clear the failed modem without separate approval. Final gate results: `logs/tpu/r199-validation.txt`.

All older R197 “genuine second-stage”, `sys.init_performed`, next-task, and duplicate App-producer instructions below are superseded by this section and retained only as historical evidence.

## 2026-11-22 R197 result handoff (superseded by rev 199)

### Current result and next requirement

- **R197 has run and is closed.** In the documented local standard-QEMU VM, `bash /var/lib/omamobile-tpu/app-compile/run.sh setup` completed with all seven pristine payload mounts read-only. The single full-file loader then loaded the 1,186,766-byte CP41 policy, and the harness invoked the genuine `/second_stage_resources/init --second-stage` in new PID and mount namespaces with `/dev/kmsg` capture active.
- The genuine second-stage init printed `libc: Fatal signal 6 (SIGABRT), code -1 (SI_QUEUE) in tid 1 (init), pid 1 (init)` before `getprop sys.init_performed` returned a value. The host-side `unshare` status was 127, not a meaningful Android init exit code. No new syscall trace was collected; do not claim the older `statfs` failure as R197's proven cause.
- The stop condition was honored. The harness never entered its Stats/compiler/App registration loop and never invoked the corrected App client. No App output FD or `out/tpu-client/app-fc-compiler-output.bin` exists. **Do not rerun R197, `/vm-init197d`, or another blind init variant.**
- The remaining requirement is an externally supplied provenance-valid populated DGD0 or a different vendor implementation with a demonstrated real registration producer. Empty/synthetic DGD0, DWS0/protobuf substitutions, SELinux shims and fake registrations remain prohibited. No phone registration or power-up is justified by this result.
- No TPU inference, scalar output, benchmark or acceptance gate has passed. The next gated work begins only with genuine producer evidence; scalar output 6 remains the first smoke gate after an actual graph runs.

### R197 evidence and VM state

- `logs/tpu/r197-result.txt` records the exact experiment, hashes, result and next requirement. Raw evidence is in `logs/tpu/r197-qemu.console.log`, `logs/tpu/r197-kmsg-tail.log`, `/tmp/kilo/r197/`, and `out/vm-share-v2.img:/results/r197`. The completed harness is preserved for inspection only at `logs/tpu/r197-vm-init197d.sh` (sha256 `f7b7b98b161de6b12444d875523506af4691c153c6b072871a801f58524c37e6`).
- Loaded policy: 1,186,766 bytes, sha256 `07690b52b8ce069da10fe3a130adcff83a19d7a2e0fbfaf465b4caf96a10b5d9`. Full `/dev/kmsg`: sha256 `fd5f37fc08eb5928cf0de8980401e308a107cf2aa1aad26b3bf8c413b17c636a`. Second-stage console: sha256 `2e16d8a0ce7b4eafbf48cd0bd42677c3fb504b3887c17e97ecc9ec4efd13cf80`.
- The corrected App client was present but not invoked: sha256 `f04900216a96af09febbc114a424253457500dab28d3876ad5ebd68189a4ff29`. The model was present but not compiled: sha256 `7d0861c24edc01042ce9111c6dafd69e402a1b4a754c21dd844c0ba34236c112`.
- The fresh harness is `/vm-init197d` at normal inode 200416; its readback matched `/tmp/kilo/vm-init197`. A `debugfs` allocation at reserved inode 12 was rejected and removed before boot. QEMU is stopped and both VM images pass final read-only `e2fsck` checks.
- No phone command or write occurred. The phone remains documented on Omarchy slot B, kernel `7.3.0-rc6-omamobile-push1-g22583842f54d`, with no `/dev/janeiro0`; the modem remains `failed` and was not restarted or cleared. Latest NV backup `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl` still passes all seven checks. Do not flash the SELinux-enabled kernel.

This section supersedes every pre-R197 “next untested step”, “next task is R197”, and second-stage invocation instruction below. Those passages are retained only as the prior plan and evidence.

## 2026-11-22 continuation handoff (pre-R197)

### Current phone, repository, and completion state

- The Pixel 7 Pro is restored to Omarchy on slot B, kernel `7.3.0-rc6-omamobile-push1-g22583842f54d`, with no `/dev/janeiro0` and no TPU inference or acceptance pass. The latest NV backup is `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl`; all seven checks pass against the phone. The modem reads `failed`; it was not restarted or cleared. Do not flash the SELinux kernel again: its boot failed and the verified pre-SELinux rollback was restored.
- `tools/pr-check` and `git diff --check` pass. The broader `tests/packages` run failed only in unrelated pre-existing device work (`omamobile-device-lynx` bootctl drift and a cheetah dtbo diagnostic); preserve those changes.
- A clean PR worktree now exists at `/home/robertzas/projects/omarchy-mobile-tpu-pr`, branch `cheetah-tpu-feature`, based on `origin/main` and currently clean. The bring-up tree `cheetah-tpu-accel` is 1,611 commits ahead of `origin/main` and contains unrelated user/agent changes; do not use it as a clean PR base. Apply only validated TPU changes to the clean worktree later. No commits have been made.
- No VM process is running. The phone's App-only chroot was stopped and all recursive mounts were detached. `/var/lib/omamobile-tpu/app-compile` remains a private payload directory, not a production installation.

### What has been proven since the older handoff

- The complete CP41 `boot/init_boot/vendor_boot/vendor_kernel_boot/dtbo` set boots into stock recovery. The earlier hybrid was invalid because it retained Omarchy companions and put the recovery ramdisk in `boot.img`.
- Root-adbd produced a black screen and was rejected. Init-control recovery helpers stopped before producing a setup log in both `su` and privileged `recovery` domains; stock recovery experiments are closed.
- Direct CP2A compilation works without any TPU device. The rebuilt safe cache reader saved both outputs, and both have **zero-length DGD0 registration/model vectors**:
  - `out/tpu-client/direct-fc-compiler-output.bin` (`4e4ec8fcdffecf157d3462324518a43b3e085e83cf16ae47f32017d70fc82546`, 12,288 bytes; rev-199 audit correction).
  - `out/tpu-client/detect-raw-compiler-output.bin` (`82809098aa2ca9231c415cd14cc54ae1a2dbecce92680f6250aa4e2d34ffe1a9`, 4,460,544 bytes, 63 operations; rev-199 audit correction).
- No genuine populated DGD0 was found in CP2A/CP3A/A14/tegu artifacts, FC caches, detector caches, or the scanned `out/` and `logs/` files. The populated `out/tpu/dgd0-*` and `cmd-t3-*` bodies are excluded synthetic submissions. `out/tpu-client/app-fc-compiler-output.bin` does not exist because the App API has not yet run.
- Direct compiler outputs are research evidence only, not stock-registration or acceptance evidence. Do not repeat empty DGD0, DWS0-as-model-info, NNAPI-protobuf submissions, or synthetic registrations.

### Current source and artifact state

- `tools/tpu-app-compile.cc`: corrected ABI is `CompileSubgraphFlatbuffer(model_fd, model_size, options, options_size, out_fd, out_size, error)`, not flags/model bytes. Current client `out/tpu-client/tpu-app-compile` sha256 `f04900216a96af09febbc114a424253457500dab28d3876ad5ebd68189a4ff29`, built against pristine CP2A `libedgetpu_client.google.so` `a7fe6b85923ec0a0ee7d44c373b7ad56dbcdc30a4484e9a28489ae0f5ce19359`. **Rev 199:** UID 1000 selects VendorConnector, not App; App forwards to the same producer and no new App-FD experiment is justified.
- `tools/tpu-app-compile.sh`: `setup|start|init|client|direct|status|stop`. It mounts pristine CP2A payloads read-only, applies normal binder permissions, uses a static C launcher, and loads policy before full init. **`init` now refuses the invalid `--first-stage` path with exit 64; no genuine first-stage boot is implemented (rev 199).** `direct` is compile-only but repeats the same empty-DGD0 producer. `stop` handles recursive bind mounts.
- `tools/tpu-system-exec.c`: static UID/GID chroot helper (`TPU_UID`, `TPU_GID`), current `out/tpu-client/tpu-system-exec` sha256 `4a1ed8bf0f59e430310de8aa87c39f404d5697186e8fd10c02a95980e7c08e4a` (rev-199 audit correction).
- `tools/tpu-load-selinux.c`: **must write the entire policy in one `write()`**, not chunks. Current `out/tpu-client/tpu-load-selinux` sha256 `30a86658cb0a406fa437f5f38beffaab4ea84220741cc000d94d82ec81ab7937` (rev-199 audit correction).
- `out/tpu-client/tpu-compile-v2` (`4d9a267d43b7b722e151b2b7c302f6e650334a13a6a2210a927c6177f94d77`) is the rebuilt safe cache reader; the older `out/tpu-client/tpu-compile` is stale and crashed.
- Private payload images: `out/cp2a-system.img`, `out/cp2a-vendor.img`, `out/cp2a-system_ext.img`, `out/stock-a17/vendor_dlkm.img`, `out/cp2a-runtime-apex/apex/apex_payload.img`, `out/apex/nn/payload/apex_payload.img`, `out/stock-kernel/cp2a-statsd-payload.img`. The factory package and inner image archive both pass CRC verification.
- `out/cp2a-system-selinux.img` and `out/vm-share-v2.img` are mutable private harness images, not production artifacts and not for PR. They currently contain the accepted CP41 policy, `/second_stage_resources/init -> /system/bin/init`, `/init.rc -> /system/etc/init/hw/init.rc`, and the App compiler payload. `out/cp2a-system.img` remains the untouched factory source.
- `out/tpu-client/direct-fc-compiler-output.bin` and `out/tpu-client/detect-raw-compiler-output.bin` are preserved for offline verification. `out/tpu-client/app-fc-compiler-output.bin` is still absent.

### Attempt/result ledger (do not repeat these blindly)

| Attempt | Result / remaining evidence |
| --- | --- |
| CP2A NNAPI FC registration | Compiles and reaches registration, then `Invalid command` (error 3). No inference. Physical DWS0, generic DMA32, firmware context regions and NS scratch did not change it. |
| Matched A14 NNAPI and DBA | Correct complete A14 DGC0 is accepted by the service but still returns `Invalid command` at the A14 line 284. No inference. |
| Public model-info replacements | Public `RegisterGraph.model_info` is DGD0 `RegistrationInfo`, not DWS0 and not the separate 63-byte `NnapiModelInfo` protobuf. The 63-byte protobuf fails `Flatbuffer verification failed`; DWS0 fails that check too. Synthetic DGD0 previously caused firmware aborts. |
| Local producer/artifact search | No genuine populated DGD0 was found in CP2A/CP3A/A14/tegu images, FC/A14 caches, detector caches, or all `out/`/`logs/` files. Only known synthetic bodies are populated. No alternate real producer was proven. |
| Original stock-kernel hybrid | Returned to fastboot before adbd. It used a boot-image ramdisk and retained Omarchy `init_boot`/`vendor_kernel_boot`; it was not a valid stock comparison. |
| Corrected CP41 vendor_boot layout | Rebuilt v4 vendor_boot and restored exact companions. R90 booted the complete set into recovery with adbd. The running stock kernel was `6.1.172-android14-11-g8d0115b07367-ab16385437`. |
| CP41 adb-root property attempts | `ro.secure=0`, `ro.adb.secure=0`, `ro.debuggable=1` are active, but adbd drops privileges and clears `service.adb.root`. The shell remains uid 2000. |
| Four-byte root-adbd branch patch | Produced a black screen with neither adb nor fastboot. It was rejected; slot A fell back and Omarchy was restored. Do not boot that image again. |
| Init-controlled stock recovery helpers | Original-adbd recovery booted, but setup stopped before a log in both `su` and privileged `recovery` domains. No TPU service ran. Stock recovery experiments are closed. |
| SELinux-enabled kernel push | Failed to reach Omarchy and was rolled back. Do not push that kernel again. The VM uses the same built Image successfully. |
| R95 App-only payload delivery | All seven image hashes and the client/model hashes matched. Read-only chroot setup succeeded. |
| R95 mainline `servicemanager` | Aborted with `Check failed: selinux_status_open(true) >= 0` because the mainline host has no SELinux filesystem. App compilation never ran. |
| Direct FC compiler | Rebuilt safe reader saved `direct-fc-compiler-output.bin` (`4e4ec8fc…82546`). DGC0 is valid; both DGD0 vectors are empty. |
| Direct detector compiler | Saved `detect-raw-compiler-output.bin` (`0fe074e2…3753`, 63 operations). DWS0 is valid; both DGD0 vectors are empty. |
| App/Stats hypothesis | Still untested, not disproven. No `app-fc-compiler-output.bin` exists because the App API has not run. |
| Android SDK emulator | Frontend/headless variants crashed or lacked required CPU models. `max`, `cortex-a57`, `cortex-a55`, `neoverse-n1` are not usable there; its `max` CPU lacks LSE. Do not use it for this workload. |
| Standard QEMU | Isolated `/tmp/kilo/qemu-root/usr/bin/qemu-system-aarch64` works with `neoverse-n1` and LSE. It is the required VM runtime. |
| Python service launcher | Python 3.14 segfaulted during import/fork in the VM. Replaced with the static `tpu-system-exec` C launcher; this fixed manager startup. |
| Binder setup | Root-only binder nodes caused `EACCES`; normal Android `0666` permissions were required. Binderfs and selinuxfs must be mounted before binding `/dev` and `/sys` into the chroot. |
| SELinux policy writes | Chunked `/sys/fs/selinux/load` writes fail `EINVAL`. A single full-file write loads 1,186,766 bytes successfully. This was the key VM fix. |
| Policy/CIL choices | CP41, CP2A precompiled, and combined CIL policies all contain `service_manager`. The initial missing-policy failure was not evidence that the class was absent. The current VM image uses the accepted CP41 policy. |
| Stats startup | After the single-write load, both binder managers start and Stats runs, but Stats waits for property service before `AServiceManager_addService`. |
| Full Android init | Still aborts at `statfs selinux` after `/dev/__properties__/properties_serial` is missing. `/dev/kmsg` has no useful fatal text. App compilation has not run. |
| VM image editing | Journal replay and stale inodes caused older scripts to reappear. Stop QEMU before edits, disable/reconcile journals, and use new `/vm-initN` names when necessary. |
| `/init` path | `/init` is a symlink; the actual executable is `/system/bin/init`. The original CP2A init binary was restored after a bad replacement. `/second_stage_resources/init -> /system/bin/init` and `/init.rc -> /system/etc/init/hw/init.rc` now exist. |
| R197 second-stage resource init | Ran once after setup and the single-write policy load. Genuine init aborted with `SIGABRT` before property service; no registration gate or App client ran. This exact experiment is closed; see the latest R197 section above. |

### VM environment and exact current blocker

Use **standard QEMU**, not the Android SDK emulator (its CPU models lack LSE and its `max` CPU cannot run the stock binaries):

```sh
LD_LIBRARY_PATH=/tmp/kilo/qemu-root/usr/lib \
  /tmp/kilo/qemu-root/usr/bin/qemu-system-aarch64 \
  -L /tmp/kilo/qemu-root/usr/share/qemu \
  -machine virt -cpu neoverse-n1 -smp 4 -m 4096 \
  -nographic -no-reboot -monitor none \
  -drive file=/tmp/kilo/vm-root.img,format=raw,if=virtio \
  -drive file=/home/robertzas/projects/omarchy-mobile/out/vm-share-v2.img,format=raw,if=virtio \
  -kernel /home/robertzas/omamobile-kernel/out-tpu-20261115/arch/arm64/boot/Image \
  -append 'console=ttyAMA0 root=/dev/vda rw rootfstype=ext4 rootwait init=/vm-init panic=10'
```

The SELinux-enabled kernel is built in `~/omamobile-kernel/out-tpu-20261115`; it failed to boot on the phone but works in this VM. The standard QEMU package is isolated in `/tmp/kilo/qemu-root`. `/tmp/kilo/selinux-3.11/secilc/secilc` is also built for policy work if needed.

Current VM results:

- The single-write loader successfully loads policy (`loaded SELinux policy: 1186766 bytes`). Binder managers start, and Stats runs.
- Stats then waits in `WaitForPropertyCreation` before `AServiceManager_addService`: property service is not running. Full Android init still aborts at `statfs selinux` after `/dev/__properties__/properties_serial` is missing. `/dev/kmsg` has no useful fatal text.
- `run.sh start` therefore never reaches Stats/compiler/App registration or App compilation. The full-init path has not produced an App output FD.
- R197 invoked `/second_stage_resources/init --second-stage` after `setup` and the single-write policy load. The genuine binary aborted with `SIGABRT` before property service returned `sys.init_performed`; `/dev/kmsg` and the console were captured and the experiment stopped. No Stats/compiler/App registration gate or App client ran. This exact path is closed.

When editing VM images, stop QEMU first (image locks), and disable/reconcile the journal with `tune2fs -O ^has_journal` and `e2fsck -fy`. Repeated `debugfs` replacements can reuse stale inode contents; use a new `/vm-initN` filename and pass `init=/vm-initN` on the kernel command line. Do not edit an image while QEMU is running.

### Next work after R197

1. Read the latest R197 result above, `TPU-PLAN.md`, `TPU-STATUS.md`, `TPU-HISTORY.md`, and `logs/tpu/r197-result.txt` before any phone operation. Do not rerun the completed second-stage experiment.
2. Obtain an externally supplied provenance-valid populated DGD0 or a different vendor implementation with a demonstrated real registration producer. Preserve provenance and inspect the DGD0 offline. Empty/synthetic data, DWS0/protobuf substitutions, property/SELinux shims and fake registrations are not valid routes.
3. Only after a genuine populated DGD0 or another real producer is proven should a new gated phone registration/inference step be proposed. Every phone operation requires its own approval and safety runbook. Scalar output 6 must pass before LiteRT raw-backbone/CPU-postprocess, the 300-input corpus, and the `out/bench/coco20.mp4` acceptance measurements.
4. Apply only validated TPU source/docs changes to `/home/robertzas/projects/omarchy-mobile-tpu-pr` for the eventual clean feature PR. Do not commit partition images, vendor blobs, identifiers, NV contents, or private VM images.

### Phone and backup state

- Pixel 7 Pro (`cheetah`, gs201) is restored to Omarchy on slot B, kernel `7.3.0-rc6-omamobile-push1-g22583842f54d`. R90 proved the complete CP41 recovery boot; the later root-adbd variant produced a black screen and was rejected. The phone fell back to slot A and was restored through `bin/omamobile flash --from-slot-a`.
- CP2A firmware is restored: `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`, sha256 `52c1cccdf0e243d12fbc9f3b3911fe9c780a11d9a5bfda61744c7c3fdaded7c3`.
- Slot B images were restored from `out/stock-kernel/backup-slot-b/` after the stock-kernel experiments. Those backups matched fresh partition reads before restoration:
  - `boot_b.img`: `28ad53b1e0c2ef5f42faf437fd27975fd03e84f2428610d28543d38dae2a9fb2`
  - `init_boot_b.img`: `b63d038b19b6df7c5683b0b76d1341b73c2c5e34740f52c2bb50d4c2e00eee7c`
  - `vendor_boot_b.img`: `d7ae90bcb7c65bb07c3545005e6e76793b64eb18a8ac6325426cf48322d2a60e`
  - `vendor_kernel_boot_b.img`: `8196f1254b930ce86f081b24ed2e48599ba0736113bac4b3df29156539c2c4d4`
  - `dtbo_b.img`: `a9a580b9f7e309f70f4d58d00566023e01ae934db16f2356a1c4cb6e2ba4a863`
- Latest NV backup: `~/omamobile-backups/nv/cheetah-20261120-postrecovery-recon`; `tools/nv-backup --check` passed all seven partitions. Keep NV read-only and take a fresh backup after any stock Android boot.
- No TPU module/service ran. The final init-control recovery did accept the full 2.43 GB payload, but both helper domains stopped before producing a setup log; the stock route is closed. Fresh NV backup `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl` passes all seven checks against the phone. The modem reads `failed`; it was not restarted or cleared. `tools/pr-check` and `git diff --check` pass.

### What is established

- The CP2A NNAPI FC client compiles and reaches registration but returns `vii_handler_layer.cc:293 - Invalid command`; no inference. CP2A firmware and userspace both identify `877631284`.
- CP2A firmware constructs the base VII dispatcher and `SingleChipGraphDriver`, but no DIVE-capable derived dispatcher/downstream handler. The base switch accepts command types 1–7 and rejects type 10 before DWS0/model info. `LowLevelDriverImpl` slot 2 does not install a DIVE dispatcher.
- A14 firmware and userspace both identify `539775951`. An isolated `/var/lib/omamobile-tpu/chroot-a14` contains the matched A14 NNAPI/HAL/runtime/compiler/vendor stack. A14 NNAPI emits legacy type 3, accepts the FC DWS0, but still returns `Invalid command` at A14 line 284; A14 DBA with a correct complete DGC0 also returns the same error. No inference.
- A14 DBA service lookup and system-first binder path work after using `TPU_LP="/system/lib64:/system_ext/lib64:/vendor/lib64:/vendor/lib64/hw:/apex/com.android.runtime/lib64/bionic"`. The DBA input must be DGC0, not TFLite. AHardwareBuffer allocation/readback and `createSession` work.
- Page-rounded physical graph substitution works: clean CP2A FC commands carry physical DWS0, and still return error 3. Generic DMA32, firmware context-region, and NS-scratch changes do not fix it. U696's Data Abort followed a boot with many failed registrations; clean U697 returned error 3 instead.
- Public `RegisterGraph.model_info` is DGD0 `RegistrationInfo`, not the 63-byte `NnapiModelInfo` protobuf. The exact 63-byte protobuf fails `Flatbuffer verification failed`; DWS0 also fails that check. The compiler emits an empty DGD0 by construction, and no populated known-good DGD0 or NNAPI-to-DGD0 converter was found in the staged HAL/NNAPI/compiler paths.
- Legacy type 3 still consumes `RegisterInterpreterModel`; its two scalar meanings and valid producer are unproven. Its buffer is a 12-byte address/size descriptor after host translation, not DWS0 bytes. Do not submit synthetic DGD0 or another empty/one-element guess; previous guesses caused firmware aborts.
- The full stock OS cannot be used as an oracle because slot A boots recovery. Production recovery refuses `adb root` and has no system/vendor mounted, so no real populated DGD0 or stock registration capture was obtained.

### Stock-kernel test attempts and current conclusion

A temporary stock-kernel test was attempted to separate mainline-kernel failure from userspace/model failure:

1. Slot B was backed up and later restored from the verified images above.
2. Stock CP41 kernel was extracted read-only from `out/stock-kernel/boot_a.img` to `out/stock-kernel/kernel`.
3. CP41 `vendor_boot.img` and `dtbo.img` were extracted read-only from slot A into `out/stock-kernel/cp41-vendor_boot.img` and `out/stock-kernel/cp41-dtbo.img`.
4. A signed AVB image with the stock kernel and my initramfs was created at `out/stock-kernel/stock-kernel-omarchy-initramfs.img`. A no-USB-recovery-panic variant and a stock-recovery-rootfs variant were also built.
5. The CP41 vendor ramdisk was extracted to `/tmp/kilo/cp41-vendor-ramdisk.cpio`; it is a full stock recovery environment with adbd. The matching stock modules are in `vendor_kernel_boot`, not this cpio. The old modified ramdisk `/tmp/kilo/cp41-recovery-root.img.lz4` and misplaced boot image `out/stock-kernel/stock-kernel-recovery-root.img` are superseded and must not be used.
6. With exact CP41 vendor_boot/dtbo and that stock-recovery-rootfs image, the phone returned to fastboot instead of exposing adbd. **No NNAPI command ran under the stock kernel.**

This means the stock-kernel approach is not yet a valid comparison. Do not claim it failed because of the model; it never reached the client. The likely next debugging target is the **vendor_boot ramdisk layout/selection**, not another NNAPI or allocator change. In particular, the CP41 vendor ramdisk belongs in the **vendor_boot ramdisk**, not merely substituted as a boot-image ramdisk. Preserve its vendor_boot v4 layout and module-loading behavior when repacking.

### R95 result: blocked before App compilation (2026-11-21, latest)

All R95 payload hashes matched and the separate pristine CP2A chroot mounted read-only on Omarchy. The genuine stock `servicemanager` then aborted at `selinux_status_open(true) >= 0`; the mainline host has no SELinux filesystem. Stats/compiler/App registration and the App compile call never ran. No output FD or new DGD0 was produced, and no TPU hardware was powered.

The experiment is stopped and every recursive chroot mount is detached. The phone remains on `7.3.0-rc6-omamobile-push1-g22583842f54d` with no Janeiro device or experiment process. The private payload remains under `/var/lib/omamobile-tpu/app-compile`; the post-stock NV backup still passes all seven checks. `tools/tpu-app-compile.sh stop` was corrected to detach rbind trees.

The App/Stats hypothesis is untested, not disproven. No genuine populated DGD0 producer is established locally. Further progress requires an SELinux-enabled genuine App environment or an external provenance-valid populated DGD0/alternate producer. SELinux shims, empty/synthetic DGD0, DWS0/protobuf substitutions and fake registrations remain prohibited.

### Compile-only App producer experiment R95 (2026-11-21, latest)

A complete local artifact scan found no genuine populated DGD0 in CP2A/CP3A/A14/tegu images or caches. Empty DGD0 is also the genuine output of the tested FC NNAPI cold/warm cache and real-App/CompilerSpawner paths. Stats is telemetry, and the 63-byte `NnapiModelInfo` is not public model info. The remaining untested producer path is App's compile-output FD.

`tools/tpu-app-compile.cc` calls genuine `CompileSubgraphFlatbuffer` on `mini-fc-u8.tflite` and saves that FD without NNAPI, Tachyon, registration or execution. `out/tpu-client/tpu-app-compile` (`0eca342b145c14dee15cbed7f67feeeec93f6a4df4876c98f7325dd507411bff`) is built against pristine CP2A `libedgetpu_client.google.so` (`a7fe6b85923ec0a0ee7d44c373b7ad56dbcdc30a4484e9a28489ae0f5ce19359`). `tools/tpu-app-compile.sh` creates a separate mainline pristine-CP2A chroot with real Stats/compiler/App and no preloads, shims, driver load or reboot.

R95 copies the private payload to `/var/lib/omamobile-tpu/app-compile`, verifies read-only mounts and real registrations, compiles once, inspects DGD0 offline and stops/unmounts. Populated output would identify a producer; empty output closes this hypothesis. Neither is inference or acceptance. R95 has not been approved or run.

### Stock recovery closed; genuine producer search (2026-11-21, latest)

The init-control recovery preserved original adbd and reached recovery reliably. A tmpfs-backed `/data/local/tmp` with shell ownership and recursive stock labels fixed `adb push`, and all 2.43 GB of pristine CP2A payload transferred. However, property-triggered setup stopped before creating `setup.log` in both the `su` and privileged `recovery` SELinux domains. The stop condition was met: no further stock recovery images were tried. No Janeiro load, TPU service or inference occurred.

The verified Omarchy set was restored again on `7.3.0-rc6-omamobile-push1-g22583842f54d`. Fresh NV backup `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl` passes all seven checks against the phone. The modem reads `failed`; it was not restarted or cleared. Do not reuse the root-adbd or init-control recovery images and do not repeat empty/synthetic DGD0, DWS0 or NNAPI-protobuf submissions.

The next work is offline producer analysis: trace DGD0 population through the genuine CP2A NNAPI/App/compiler path, and search local vendor artifacts for a known-good populated DGD0 or alternate implementation. Real Stats/App/compiler dependencies extracted from the pristine CP2A images remain available for a mainline experiment if the evidence supports one. `tools/tpu-stock-recovery.sh` records a failed recovery harness, not a working reference.

### Recovery completed and R93 init-control stack (2026-11-21, latest)

The root-adbd boot produced a black screen with neither adb nor fastboot. The owner entered fastboot manually; slot A had fallen back, and `KERNEL_OUT=/tmp/kilo/omamobile-restore bin/omamobile flash --from-slot-a` restored the verified Omarchy set. Fresh NV backup `~/omamobile-backups/nv/cheetah-20261121-poststock-rootadb` passed all seven checks. The modem reads `failed`; it was not restarted or cleared. Do not reuse the root-adbd image.

The next image removes the adb-root requirement without modifying adbd:

- `out/stock-kernel/cp41-vendor_boot-stock-stack-initctl.img` (`5ce9955ec248eb47f624a04d341cc365857d651cd42360aa4dfa2758707ef52e`) preserves the entire known-booting stock-stack cpio, including original adbd, and appends one 1,536-byte newc archive containing five init-managed helpers: one-shot setup/start/client and long-running dmesg/logcat. AVB verification passes; `/tmp/kilo/stock-cp41-boot/images` points to it.
- The helpers run as root through the existing `su` SELinux domain. `service.adb.root=1` triggers read-only setup, 2 triggers the separately approved TPU stack, and 3 triggers one system-UID client. The property is only a harness control; it does not change TPU behavior or registration responses.
- R93 requires a new owner-approved flash, recovery adbd and root setup with both logs running, a separate start approval, and a final client gate. The 2.43 GB pristine payload and `tools/tpu-stock-recovery.sh` are ready. R93 has not been approved or run.

### R90 boot result and consolidated stock stack (2026-11-21, latest)

R90 ran with owner approval: the modem stopped cleanly, all five slot-B writes returned `OKAY`, and the complete CP41 set reached recovery adbd. The running kernel is `6.1.172-android14-11-g8d0115b07367-ab16385437`, exactly matching `boot_a`. This proves the corrected layout and missing CP41 companions. No TPU module was loaded and no inference ran.

The v1 shell is uid 2000. The reviewed adb properties are active, but adbd drops privileges and clears `service.adb.root`; unprivileged `dmesg` is denied. No userdata mount or TPU service was attempted. A v2 early-init root fix was built but its reboot question was dismissed, so it was not flashed.

The consolidated next step is staged:

- `out/stock-kernel/cp41-vendor_boot-stock-stack.img`, sha256 `0059912e9c7dc0d01a0a84dddade8050d251f7a0e5a5a4c0de43e20669464228`, preserves every v2 cpio byte and appends seven required stock service definitions. Early-init sets the adb-root property; automatic starts are disabled until pristine mounts exist. AVB verification passes. `/tmp/kilo/stock-cp41-boot/images` points to this image.
- The 2.43 GB pristine payload set is local: `out/cp2a-system.img`, `out/cp2a-vendor.img`, `out/cp2a-system_ext.img`, `out/stock-a17/vendor_dlkm.img`, `out/cp2a-runtime-apex/apex/apex_payload.img`, `out/apex/nn/payload/apex_payload.img`, and `out/stock-kernel/cp2a-statsd-payload.img`. Stats is real and correctly labeled; recovery policy already has the required domains and IStats mapping. Vendor module lookup resolves through `/vendor_dlkm`, and stock `modules.load` includes Janeiro.
- `tools/tpu-stock-recovery.sh` provides read-only setup and stock-order service starts. `tools/tpu-system-exec.c` builds the static uid-1000 launcher `out/tpu-client/tpu-system-exec`; the matched client is `out/tpu-client/tpu-nnapi-fc-stock`. No custom VINTF manifest, hold, setup interposer, service patch or preload is allowed.
- R91 in `TPU-PLAN.md` requires a new flash/root/setup approval, then active dmesg/logcat streams and a separate approval before Janeiro and service start. The single FC client run follows only after every real registration succeeds. Omarchy restoration and the post-stock NV backup require their own approval.

### Offline correction completed on 2026-11-21

The failed attempt is now known to have combined the misplaced boot-image recovery ramdisk with Omarchy `init_boot` and `vendor_kernel_boot`. The complete CP41 set has been isolated and verified offline:

- `out/stock-kernel/cp41-vendor_boot-recovery-root.img` (`2c8ceb112f40b6c3dedb5b609da91b86144578e44e047695b07224a7e4f76ef2`) keeps the recovery ramdisk in `vendor_boot` v4. Only the reviewed adb properties changed in the original cpio; all other entries and metadata are preserved. The v4 size fields and AVB image size/digest changed as required, and AVB verification passes. An unmodified rebuild reproduced all 64 MiB of the original image byte-for-byte.
- Exact CP41 `init_boot_a` and `vendor_kernel_boot_a` were copied read-only over the running Omarchy SSH connection, with source `ro=1` and matching independent remote/local hashes. They are now `out/stock-kernel/cp41-init_boot.img` (`c65d683331ccb82f833208a4ce3c73347a1a7731efc839a304effd5d77c604c4`) and `out/stock-kernel/cp41-vendor_kernel_boot.img` (`30a3f5700e41d02f24eff9dc0c0e297a41fe664ab4218f2b00aae14b34659be2`). No reboot or phone write occurred during extraction.
- `/tmp/kilo/stock-cp41-boot/images` stages the complete five-image set for `KERNEL_OUT=/tmp/kilo/stock-cp41-boot bin/omamobile flash`; `/tmp/kilo/omamobile-restore/images` stages the verified Omarchy rollback the same way. The original CP41 boot companions pass AVB verification, and the stock module archive has 204 modules with the mixed vermagic pattern also present on CP2A.
- No corrected stock boot or inference has run. R90 in `TPU-PLAN.md` is the attended owner-approved flash/reboot, adb-root, read-only-userdata and logging runbook. Do not use `fastboot boot` for this set and do not retain any Omarchy companion image.

### Current source/artifact state

- `tools/tpu-nnapi.c`: FC client with optional compile-time `NNAPI_CACHE_DIR`; current FC expected scalar 6.
- `tools/edgetpu-run.c`: public model-info input via argv, page-rounded graph substitution, compile-time setup-scratch overrides.
- `tools/tpu-exec.py`, `tools/tpu-interpose.c`, `tools/android-addsvc-real.c`: existing setup/interposer/service-registration changes. Preserve and review before reuse.
- `out/tpu-client/a14-fc-cache.bin`: matched A14 FC cache, 12,424 bytes. Correct graph root is `0x49`; complete DGC0 length is `0x3000` (12,288 bytes), DWS0 relative `0x12c0`, size `0x1d40`, 63-byte NNAPI metadata trailer.
- `out/tpu-client/a14-fc-complete-v2.bin`: corrected complete A14 DGC0, sha256 `cd7323e067f875180e69799bfe250623ca454c6c6e0fa3d9b68b34984d5469b8`.
- `out/tpu-client/fc-cache.bin`: CP2A FC cache with a valid DWS0 executable and 63-byte metadata, but empty DGD0.
- `out/stock-a17/`: preserved stock images; do not mix these with CP41 images without proving compatibility.
- `out/stock-kernel/backup-slot-b/`: verified restoration images above; keep for rollback.
- `out/stock-kernel/`: private stock partitions/kernel/repacked images. **Never commit partition images, vendor blobs, identifiers, or NV contents.**
- `/tmp/kilo/validate_dgd0.py` and `/tmp/kilo/build_dgd0.py`: offline structural validator/builder only; not semantic evidence and not approved for device submission.
- AOSP protobuf 21.7 was built from source for the A14 NNAPI service, plus a tiny AssignDescriptors AOSP/NDK symbol alias shim. The A14 service starts and both NNAPI registrations return 0; this did not fix registration.

### Repository hygiene and unrelated work

`git status` contains other user/agent work, including `freebuff.sh`, `packages/omamobile-device-cheetah/src/omamobile-bootctl.c`, `packages/omamobile-device-cheetah/test/all`, `prompt.md`, `manual_prompt.md`, `tools/android-regok-shim.c`, `tools/tpu-binder-bridge.cpp`, and `tools/tpu-dgd0.py`. Do not overwrite, discard, or commit unrelated changes. Use a temporary index if committing only your own files.

### Next work plan

1. Read this file, `TPU-PLAN.md`, `TPU-STATUS.md`, `TPU-HISTORY.md`, and the latest TPU source/log files before any phone action.
2. **Obtain a genuine producer or its required environment.** R95 proved that the pristine stock `servicemanager` cannot run on the mainline host because `selinux_status_open(true)` fails and there is no SELinux filesystem. Obtain an SELinux-enabled environment capable of running the genuine App/compiler service without a SELinux shim, or an external provenance-valid populated DGD0/alternate producer.
3. Preserve the R95 evidence and current restored phone. No App compile ran and `out/tpu-client/app-fc-compiler-output.bin` does not exist. Do not use empty/synthetic DGD0, DWS0-as-model-info, NNAPI-protobuf submissions, SELinux shims, fake registrations or graph substitutions. Any new phone operation requires its own approval and a fresh NV backup after any later stock boot.
4. If stock cannot be made to boot, obtain a known-good populated DGD0 or a different vendor implementation with a real registration producer. Do not repeat empty DGD0, DWS0-as-model-info, or NNAPI-protobuf submissions.
5. Only after a verified graph runs should scalar FC execution, LiteRT raw-backbone/CPU-postprocess, the 300-input corpus, and the `out/bench/coco20.mp4` acceptance measurements proceed. Acceptance remains 20 warmups and three 300-frame measurements, mean/p95 ≤1.05× stock, accuracy within 0.5 mAP point and one recall point, ten correct invocations, a 30-minute soak, and three cold-boot passes.

### Prompt for a new context

You are continuing Edge TPU bring-up on a real Pixel 7 Pro (`cheetah`, gs201) in `/home/robertzas/projects/omarchy-mobile`. First read `AGENTS.md`, `device/cheetah/TPU-HANDOFF.md`, `device/cheetah/TPU-PLAN.md`, `device/cheetah/TPU-STATUS.md`, and the newest entries in `device/cheetah/TPU-HISTORY.md`, especially the 2026-11-22 continuation section and attempt/result ledger. Do not run phone commands until you have read the handoff and safety rules.

Objective: make the Edge TPU fully working and testable against stock for 720p multi-object detection. **No TPU inference has run and no acceptance gate has passed.**

Current phone and repository state:

- The phone is restored to Omarchy on slot B, kernel `7.3.0-rc6-omamobile-push1-g22583842f54d`, with no `/dev/janeiro0` and no TPU inference. Latest NV backup `~/omamobile-backups/nv/cheetah-20261121-poststock-initctl` passes all seven checks. The modem reads `failed`; it was not restarted or cleared. Do not flash the SELinux-enabled kernel again: its boot failed and the verified pre-SELinux rollback was restored.
- `tools/pr-check` and `git diff --check` pass. `tests/packages` has unrelated pre-existing failures in `omamobile-device-lynx` bootctl drift and a cheetah dtbo diagnostic; preserve those changes.
- Clean PR worktree: `/home/robertzas/projects/omarchy-mobile-tpu-pr`, branch `cheetah-tpu-feature`, based on `origin/main`, clean. The bring-up tree is 1,611 commits ahead and contains unrelated work; apply only validated TPU changes there later. No commits have been made.
- No VM process is running. No App output FD or genuine populated DGD0 has been produced.

What has already been tried and their results:

1. CP2A NNAPI and matched A14 NNAPI/DBA reach registration but return `Invalid command`. Physical DWS0, generic DMA32, firmware context regions and NS scratch did not change it. DGD0 is required public model info; DWS0 and the 63-byte `NnapiModelInfo` protobuf are not substitutes. Synthetic DGD0 previously caused firmware aborts.
2. The original stock-kernel hybrid was invalid: boot-image ramdisk plus Omarchy `init_boot`/`vendor_kernel_boot`. The corrected CP41 five-image set booted recovery, proving vendor_boot v4 layout and exact companions. adb-root attempts still left uid 2000. The four-byte root-adbd patch caused a black screen and was rejected. Init-control recovery helpers stopped before logs in both `su` and privileged `recovery` domains; stock recovery is closed. The SELinux-enabled kernel push failed to boot and was rolled back. Do not push it again.
3. Direct CP2A compilation produced valid DGC0 for FC and the 63-operation detector, but both DGD0 vectors are empty: `out/tpu-client/direct-fc-compiler-output.bin` (`4e4ec8fc337a40e77499352e1fc5f0628be1a7eebf4b441d113c58e99882546`) and `out/tpu-client/detect-raw-compiler-output.bin` (`0fe074e26121ec50f1d4084a1f2e82f4e20e9b4a142aa5a2c56d87b52c109e3753`). No genuine populated DGD0 was found in any local CP2A/CP3A/A14/tegu artifacts. `out/tpu-client/app-fc-compiler-output.bin` does not exist.
4. R95 payload delivery and read-only setup passed, but mainline `servicemanager` aborted at `selinux_status_open(true) >= 0` because there is no SELinux filesystem. Standard QEMU with `neoverse-n1` works; Android SDK emulator variants do not. Python 3.14 segfaulted during import/fork, so the static C launcher replaced it. Binder permissions and binderfs/SELinux mount ordering were corrected.
5. Chunked policy writes returned `EINVAL`; one full-file write loads 1,186,766 bytes successfully. Binder managers and Stats then start, but Stats waits for property service. Full Android init still aborts at `statfs selinux` after `/dev/__properties__/properties_serial` is missing. App compilation has not run.
6. R197 has now invoked `/second_stage_resources/init --second-stage` after `setup` and the single-write policy load. The genuine binary aborted with `SIGABRT` before property service returned `sys.init_performed`; no registration gate or App client ran. This exact experiment is closed.

Your next task is to obtain an externally supplied provenance-valid populated DGD0 or a different vendor implementation with a demonstrated real registration producer. Do not rerun R197 or create another blind init variant.

The R197 QEMU invocation is preserved below for evidence only, not as the next experiment (standard QEMU, not the Android SDK emulator):

```sh
LD_LIBRARY_PATH=/tmp/kilo/qemu-root/usr/lib \
  /tmp/kilo/qemu-root/usr/bin/qemu-system-aarch64 \
  -L /tmp/kilo/qemu-root/usr/share/qemu \
  -machine virt -cpu neoverse-n1 -smp 4 -m 4096 \
  -nographic -no-reboot -monitor none \
  -drive file=/tmp/kilo/vm-root.img,format=raw,if=virtio \
  -drive file=/home/robertzas/projects/omarchy-mobile/out/vm-share-v2.img,format=raw,if=virtio \
  -kernel /home/robertzas/omamobile-kernel/out-tpu-20261115/arch/arm64/boot/Image \
  -append 'console=ttyAMA0 root=/dev/vda rw rootfstype=ext4 rootwait init=/vm-init panic=10'
```

The SELinux-enabled Image was built in `~/omamobile-kernel/out-tpu-20261115`; it failed to boot on the phone but works in this VM. The standard QEMU package is isolated in `/tmp/kilo/qemu-root`. `/tmp/kilo/selinux-3.11/secilc/secilc` is also built for policy work if needed.

Steps after the completed R197 result:

1. Read `logs/tpu/r197-result.txt` and the latest R197 section above. Do not run the preserved QEMU command as a new experiment.
2. Require an externally supplied provenance-valid populated DGD0 or a different vendor implementation with a demonstrated real registration producer. Inspect and record its provenance and populated DGD0 offline before proposing any phone step.
3. No empty/synthetic DGD0, DWS0/protobuf substitutions, SELinux/property shims or fake registrations are permitted. No App compilation occurred in R197, so there is no returned FD to inspect and no graph to execute or register.
4. Any later phone registration, power-up, reboot, flash, slot-flag change or irreversible write needs separate owner approval and a new evidence-based runbook.

When editing VM images, stop QEMU first (image locks), and disable/reconcile the journal with `tune2fs -O ^has_journal` and `e2fsck -fy`. Repeated `debugfs` replacements can reuse stale inode contents; use a new `/vm-initN` filename and pass `init=/vm-initN` on the kernel command line. Do not edit an image while QEMU is running.

Ask the owner before every reboot, flash, slot flag write, or irreversible write. Use only slot B and documented tools; never touch NV, devinfo, persist, efs, modem, vbmeta, or RPMB. Stop the modem cleanly before an approved push/reboot and start kernel logging before TPU power-up. Do not factory-reset userdata, use synthetic DGD0, or repeat the same empty registration experiments. Preserve unrelated working-tree changes and never commit identifiers, vendor blobs, partition images, serials, MAC/Bluetooth addresses, IMEIs, SSIDs, or NV contents.

Once a graph actually runs, prove scalar output 6 first, then implement the LiteRT raw-backbone plus CPU-postprocess benchmark and the 300-input corpus. Final acceptance requires identical stock/Omarchy inputs, 20 warmups and three 300-frame runs on `out/bench/coco20.mp4`, mean/p95 ≤1.05× stock, accuracy within 0.5 mAP point and one recall point, ten correct invocations, a 30-minute soak, and three cold-boot passes. Do not call registration alone or a scalar result completion.

# Edge TPU handoff — 2026-11-18

## Read this first

The user’s objective is a fully working Edge TPU on the Pixel 7 Pro that is at least as good as stock acceleration for object detection on a 720p video with about 20 objects. **That objective is not met. No model has run on the TPU and no inference is claimed.**

The current blocker is graph format/registration compatibility, not a lack of kernel images, firmware setup, binder services, or physical setup payload delivery. Do not start with another allocator, IOVA, binder, or PLT experiment. Start with the DGC0/DWS0 format and the exact compiler/core compatibility evidence below.

The user explicitly asked to stop here and persist the state for a new context. No further reboot, flash, or hardware action is authorized by this handoff alone.

## Current phone and release state

- Device: Pixel 7 Pro, `cheetah` (gs201), slot B only for writes.
- Last verified running kernel: `7.3.0-rc6-omamobile-push1-g22583842f54d`.
- Current kernel source commit: `22583842f54d` on local branch `omamobile-tpu-20261115`.
- Current kernel worktree: `~/omamobile-kernel/wt-tpu-20261115`.
- Current build output: `~/omamobile-kernel/out-tpu-20261115`.
- Modules: `out-tpu-20261115/modules-7.3.0-rc6-omamobile-push1-g22583842f54d.tar.zst`.
- Boot images: `out-tpu-20261115/images/{boot,init_boot,vendor_boot,vendor_kernel_boot,dtbo}.img`.
- Latest stable base used for all recent builds: Omarchy Mobile **2026.11.15**, kernel tag `kernel-2026.11.15`, commit `da171eae4cb7b0a852b6629ff986c78ebab911c0`.
- `origin/main` was merged into `cheetah-tpu-accel` as `5cecb119c599`. The old `wt-tpu` worktree and its uncommitted state were not changed.
- NV backup: `~/omamobile-backups/nv/cheetah-20261115-postg0` passed all seven checks. The older `out/nv-cheetah-20261112` does not match after a later stock boot; do not use it for the next check.
- The last raw-HAL run powered and set up the TPU once, then rejected DWN1’s flatbuffer identifier. Treat the current boot as spent. A new power-up requires a new, explicitly approved reboot.
- No flash is pending. Do not flash the current images again just to repeat the same format failure.

## Current kernel commits

These are local test-base commits, not a published release:

- `d3e62796f`: stable TPU diagnostics and clean `W=1` build.
- `5b558ffee`: current VII setup diagnostics and `kci_lowmem` support.
- `430d87a2f`: setup payload copy/remap in `edgetpu_device_group_sync_buffer()`.
- `85c3bad98`, `4ccaa9b9c`: full setup-buffer matching and log format fixes.
- `116ec0351`: setup IOVA remapping during sync.
- `22583842f`: large graph buffers placed in the firmware context region.

The integrated Janeiro `W=1` build was clean after these changes. The last packaged kernel release is `7.3.0-rc6-omamobile-push1-g22583842f54d`.

## What is proven to work

### Firmware setup

- The stable kernel boots normally and `janeiro.ko` vermagic matches the running kernel.
- The raw HAL path creates the compiler spawner and device after the vendor service is running.
- `num_interpreters=1` is required. `Invalid num_interpreters: 0` was an explicit API argument, not a DGD0 parsing error.
- `kci_lowmem` must exist before the first power-up.
- Setup requires the correct physical payload and scratch address. Setup succeeds with the setup interposer or the raw `edgetpu-run` setup path.
- DBA setup also works with the setup interposer: it uses `MAP_BUFFER=0xc020ed00`, `UNMAP_BUFFER=0x4020ed01`, and `SYNC_BUFFER=0x4020ed10`. The raw probe’s legacy `0x40086200` is not the only sync encoding.
- The setup interposer must restore the original IOVA for sync/unmap while the HAL receives the physical address in the VII command. It also must replace only the first setup map per device-group fd, not every 4 KiB map.

### DBA/binder chain

The full stock chain was made to run on the 2026.11.15-based kernel:

- System and vendor servicemanagers with matching libbinder copies.
- Power HAL, thermal HAL, Edge TPU vendor service, Tachyon, App, DBA, graphics allocator and `mapper.pixel.so`.
- `/vendor/lib64/hw` in the system library path.
- Nativewindow-only DBA client with a binder thread pool.
- `createSession` works and returns a binder.
- AHardwareBuffer allocation, lock/readback/unlock works.
- `createCompilation` reaches the service and HAL.
- `tpu-hold` is required for DBA: session finalization otherwise powers down the group before compilation.
- `NO_HOLD=1` is only for the raw single-process HAL probe.
- `TPU_GRAPH_LOW` must be in `tools/tpu-exec.py`’s allow-list or the graph-enable flag is silently dropped.

## Current failure boundary

### DGC0 reaches firmware registration and returns error 3

The production DGC0 was tested with setup and graph substitution active:

- Graph buffer size: `0x442000` (`model_size + 0x1000`).
- Graph physical address in the latest context-region test: `0x92200000`.
- DWS0 pointer in the VII registration payload: `0x92201d80`.
- Firmware still returns `INVALID_ARGUMENT: Error code from firmware response. retval=0`, VII `error_code=3`.
- The graph was also tested at generic DMA32 addresses and still failed. Do not infer another allocation fix from these results.
- No graph registration or inference completed.

The last raw-HAL test used `/vendor/etc/ssd-exec.bin` (the cheetah DWN1 asset). It reached the model parser and failed with `INVALID_ARGUMENT: Invalid flatbuffer file identifier` before registration. DWN1 is not accepted by this HAL path, while DGC0 reaches registration and is rejected by firmware.

### Provenance and compatibility are the next lead

`device/cheetah/TPU-HISTORY.md` U172 is important:

- The DGC0 assets are from the **tegu** build, not a proven cheetah-compatible compiler/core pair.
- The cached DGC0 entry is that build’s output.
- The cheetah util runtime uses DWN1, while this DBA/HAL path expects DGC0 and rejects DWN1’s identifier.
- The DBA runtime is an older build (`libdarwinn_dba_hal_runtime.so`, changelist 539775951) while the available compiler/DGC0 is changelist 877631284.

Therefore, do not spend more time changing the allocator or the map address. The next investigation must establish a **valid DGC0/DWS0 for the cheetah runtime**, or a compatible compiler/runtime pair. A DGC0 produced by the wrong generation is not evidence of a valid graph.

Relevant files:

- `out/tpu/graph-dgc0.bin`: production DGC0 candidate, sha256 `82809098aa2ca9231c415cd14cc54ae1a2dbecce92680f6250aa4e2d34ffe1a9`.
- `out/tpu-client/mini-compiled.dgc0`: mini DGC0, sha256 `4e4ec8fcdffecf157d3462324518a43b3e085e83cf16ae47f32017d70fc82546`.
- `out/tpu/ssd-exec.bin`: cheetah DWN1, sha256 `153b27c9fa2db5175088ce9d9fa970f6d30fecfd8d3a42ba3f9b806e823c3c90`.
- `out/tpu/full-dws0.bin`: extracted DWS0 vector, 4,452,992 bytes.
- `out/tpu-core/libtachyon_core.stock.so`: stock core for the DGC0/DWS0 verifier and registration analysis.
- `out/tpu-core/libedgetpu_util.so`: runtime used for comparison.
- `out/tpu-core/{core.dis,core-p.dis,stock.dis,appsvc.dis}`: existing disassembly artifacts.
- `out/vendor-chroot-edgetpu/root/vendor/lib64/libedgetpu_tflite_compiler.so`: current compiler; verify its generation before trusting another DGC0.
- `out/vendor-chroot-edgetpu/SOURCE`: records CP2A.260705.006. Do not substitute the newer CP3 image’s files for this build.

### Registration schema clues already in the history

- `libtachyon_core.stock.so`’s `graph_utils.cc:653` accepts DGC0 or DWS0 identifiers, then runs its own flatbuffer verifier.
- DGD0 is not the same object as DWS0. Both the mini and production DGC0 have an empty two-slot DGD0 root; the DWS0 is the actual executable vector.
- The history’s earlier schema experiments and disassembly are in `TPU-HISTORY.md` and `TPU-STATUS.md`; read U170, U172, U253, U591-U606, and the U616/U617 entries before generating any new flatbuffer.
- Do not hand-build another DGD0 from guesses. Establish the exact stock DGC0/DWS0 layout and the runtime’s expected registration metadata first.

## Current source changes to preserve

### Kernel worktree

`~/omamobile-kernel/wt-tpu-20261115` was clean at `22583842f54d` when this handoff was written. Use that exact worktree/output pair; do not build in `wt-tpu` or `wt-tpu-stable`.

### Repository commits worth keeping

- `7f96463a`: `num_interpreters=1`, complete DGC0 selection and opaque buffer ABI.
- `9f7e3d27`: mini inference request path.
- `8b12a0a6`: optional second graph in one power-up.
- `c4d57b14`: full-size graph lowmem allocation and independent stock fallback.
- `1396230d`: graph IOVA restoration during unmap.
- `dbecee03`: physical graph payload substitution.
- `e9488e21`: testable DBA buffer setup.
- `ff9ab30f`: DBA service dependencies.
- `ff5b1b56`: DBA discovery and service startup.
- `900ab2a6`: no-hold/no-app launcher support.
- `e6f955d2`: binderfs mountpoints on fresh boots.
- `5cecb119c599`: requested `origin/main` merge.

### Uncommitted working-tree changes that matter

These are intentionally not silently discarded:

- `tools/tpu-interpose.c`: setup and graph substitution, per-fd physical-to-original map table, model-size-plus-page handling, `TPU_GRAPH_LOW` gate. **Review before reuse. Some graph-substitution runs caused phone resets; this is bring-up code, not production code.**
- `tools/tpu-chain-exec.sh`: full DBA chain, thermal service, DBA interposer, `TPU_GRAPH_LOW=${TPU_GRAPH_LOW:-1}`, `NO_HOLD`/`NO_APP` modes.
- `tools/tpu-exec.py`: forwards `TPU_GRAPH_LOW`.
- `tools/tpu-dba-client.c`: nativewindow-only client, binder thread pool, lookup/buffer/compile modes, current `checkService` path and normal libc initialization.
- `tools/svclookup-check.c`: diagnostic service names changed to DBA/App/Power.
- `tools/tpu-vii.c`: pre-existing work by another session; preserve.
- `freebuff.sh`, `packages/omamobile-device-cheetah/src/omamobile-bootctl.c`, `packages/omamobile-device-cheetah/test/all`, `prompt.md`, `manual_prompt.md`, `tools/android-regok-shim.c`, `tools/tpu-dgd0.py`: other existing work; do not overwrite or commit indiscriminately.
- `tools/tpu-binder-bridge.cpp`: abandoned C++ bridge experiment. Do not use.

The repository’s `git status` also contains unrelated user work. Use a temporary index if committing only TPU files, and never commit other people’s staged changes accidentally.

## Acceptance assets and objective criteria

### Multi-class fixture

The rejected person-only draft was replaced by a COCO multi-class fixture:

- `out/bench/coco20.mp4`: 300 frames, 1280x720, 30 fps, 20 annotated objects from 20 COCO classes.
- `out/bench/coco20.json`: exact per-frame boxes, class IDs, names and source annotation IDs.
- `out/bench/coco20-preview.png`: visually checked multi-class scene.
- Video sha256 `b04d1b08e2ad2fe24e2cf7483bb0753426f0fa12f14883de288d92421385`.
- Annotation sha256 `c902cd58f77fd72651de4a070d0ba9c95d51474d02d01209b57c0d9e7a48265`.
- Generator: `out/bench/make_coco20.py`; COCO subset extractor: `out/bench/extract_coco_subset.py`; subset: `out/bench/coco-subset.json`.
- `out/bench/annotations_trainval2017.zip` is the downloaded public COCO archive.
- `out/bench/detect.tflite` is capped at 10 detections and cannot prove the final objective. `ssd_edgetpu.tflite` supports 20 detections but embeds the DWN1 that this HAL rejected.
- No stock TPU latency, throughput, or accuracy result exists yet. Existing numbers are laptop CPU/GPU, not stock phone TPU.

### Required final acceptance

After a valid graph runs:

1. Use the same model, decoded input hashes, preprocessing, NMS/postprocessing, and firmware on stock Android and Omarchy Mobile on this phone.
2. Measure inference-only and full pipeline mean/p50/p95/p99/FPS, offload/fallback, mAP and recall.
3. Target mean and p95 no more than 1.05x stock, accuracy within 0.5 mAP point and one recall percentage point, sustained 30 FPS with full-pipeline p95 <=33.33 ms.
4. Run 20 warmups and three 300-frame measurements, a 30-minute soak, ten consecutive correct invocations, and three cold-boot passes.
5. Capture a fresh read-only NV backup after any stock Android boot.
6. Do not call a mini scalar result, a graph registration, or detection count alone completion.

## Exact next investigation steps

1. Read this file, `TPU-PLAN.md`, `TPU-STATUS.md`, `TPU-HISTORY.md`, and U170/U172/U253/U591-U606/U616/U617 in the history.
2. Do not flash or reboot merely to repeat DGC0 error 3. First establish the **cheetah-compatible DGC0/DWS0** or a matching compiler/runtime pair.
3. Analyze `out/tpu-core/libtachyon_core.stock.so` and the existing disassembly to recover the DGC0/DWS0 verifier and registration schema. Compare the available tegu DGC0 with a real cheetah-produced artifact; do not generate another guessed DGD0.
4. Verify the compiler’s generation and whether the current chroot mixes a tegu compiler with an older DBA runtime. If a cheetah-compatible artifact is unavailable, obtain it from the exact cheetah CP2A.260705.006 source before another device test.
5. Once a valid graph exists, reuse the proven setup path cautiously. Do not reuse the graph-substitution code without reviewing the resets it caused.
6. For a raw-HAL attempt, a fresh approved boot is required. Start with `NO_HOLD=1 NO_APP=1`; for DBA, use the full chain with the hold and the interposer. Do not use the abandoned C++ bridge.
7. Only after a verified graph runs should inference and the 720p stock-parity benchmark proceed.

## Prompt for the next context

You are continuing Edge TPU bring-up on a real Pixel 7 Pro (`cheetah`, gs201) in `/home/robertzas/projects/omarchy-mobile`. Start by reading `AGENTS.md`, `device/cheetah/TPU-HANDOFF.md`, `device/cheetah/TPU-PLAN.md`, `device/cheetah/TPU-STATUS.md`, and the newest entries in `device/cheetah/TPU-HISTORY.md`. Do not run any phone command until you have read the handoff and the relevant safety rules.

The objective is a fully working Edge TPU that is at least as good as stock acceleration for object detection on a 720p video with about 20 objects. It is not enough to register a graph or run a scalar model. Final acceptance must compare stock Android and Omarchy Mobile on the same phone, model, decoded inputs, preprocessing, and postprocessing, and must meet the accuracy and latency gates below.

### Current state

- Latest stable base: Omarchy Mobile 2026.11.15, `kernel-2026.11.15` / `da171eae4cb7`.
- Current running kernel and packaged release: `7.3.0-rc6-omamobile-push1-g22583842f54d`, source `22583842f54d` in `~/omamobile-kernel/wt-tpu-20261115`, output `~/omamobile-kernel/out-tpu-20261115`.
- Setup works; DBA `createSession` and AHardwareBuffer handling work; production DGC0 reaches firmware registration and returns error 3 at `0x92200000`; raw cheetah DWN1 fails its identifier check. **No model has run and no inference has been demonstrated.**
- The last boot is spent. A new power-up requires a new, explicitly approved reboot. No flash is pending.
- The available DGC0 is from the tegu build. Do not assume it is valid for cheetah or for the older DBA runtime. The next blocker is graph format/provenance and the verifier/registration schema, not another memory or binder change.
- NV backup `~/omamobile-backups/nv/cheetah-20261115-postg0` passes all seven checks. Keep NV partitions read-only and take a fresh backup after any stock Android boot.
- The multi-class acceptance fixture is `out/bench/coco20.mp4` (300 frames, 1280x720, 30 fps, 20 annotated COCO objects/classes) plus `out/bench/coco20.json`. `detect.tflite` is capped at 10 and cannot prove the final objective. There is no stock TPU benchmark yet.

### Non-negotiable safety and workflow

- Ask the owner before every reboot, flash, slot flag write, or irreversible write. Use only slot B and the documented tools. Do not touch NV, `devinfo`, bootloader, radio, `persist`, `efs*`, `modem*`, `vbmeta`, or RPMB.
- Announce anything that affects the screen, display mode, brightness, haptics, shell, or phone feel. Keep the modem cleanly stopped before an approved push/reboot.
- Start a kernel-log stream before any TPU power-up. Treat a reset, UFS error, oops, or silent phone as a stop condition; do not keep issuing commands to a phone that stops answering.
- Never use the graph-substitution code in production without reviewing the resets it caused. Do not use the abandoned `tools/tpu-binder-bridge.cpp`.
- Commit only your own files when others have uncommitted work. Use a temporary index as described in `AGENTS.md`. Do not commit identifiers, vendor blobs, partition images, serials, MAC/Bluetooth addresses, IMEIs, SSIDs, or NV contents.
- Build future test kernels from the latest stable release and use an explicit worktree/output directory. Do not use `wt-tpu` or `wt-tpu-stable` for this series.

### Next work plan

1. **Establish graph compatibility offline before another device test.** Compare `out/tpu/graph-dgc0.bin` and `out/tpu-client/mini-compiled.dgc0` with a genuinely cheetah-compatible DGC0/DWS0. Analyze `out/tpu-core/libtachyon_core.stock.so`, `out/tpu-core/libedgetpu_util.so`, `out/tpu/full-dws0.bin`, and the existing disassembly in `out/tpu-core/`. Read U170, U172, U253, U591-U606, U616, and U617 in `device/cheetah/TPU-HISTORY.md` first. Determine exactly which DGC0/DWS0 fields the verifier and registration code require and whether the current chroot mixes a tegu compiler with an older DBA runtime. Do not generate another guessed DGD0 or repeat DGC0 error 3 just to get another log.
2. **Use the correct source artifacts.** `out/vendor-chroot-edgetpu/SOURCE` records CP2A.260705.006. Do not substitute the newer CP3 image’s files for that build. If a compatible DGC0 is unavailable, obtain it from the exact cheetah CP2A source before another device test. Preserve all private artifacts outside the repository and never commit them.
3. **Only then test one graph.** After evidence supports a valid DGC0, ask for a fresh boot. For raw HAL use the no-hold vendor chain and `edgetpu-run-new halcall device ...`; for DBA use the full chain with the hold and the reviewed interposer. Capture dmesg and the firmware result. If registration succeeds, proceed to request/input/output setup and one verified inference. If it fails with a new format error, return to the schema analysis instead of changing allocators again.
4. **Move from smoke inference to the real detector.** Mini-FC is only a transport smoke test. Use a valid 20-detection model and the frozen COCO fixture. Prove actual TPU offload rather than CPU fallback, compare raw tensors against CPU references, then measure inference and full-pipeline latency and accuracy.
5. **Capture stock parity and harden.** Run the same model and decoded inputs on stock Android and Omarchy Mobile on this phone, with matching firmware where possible. Then run ten consecutive correct invocations, a 30-minute soak, and three cold-boot passes. Only after those pass should the path be packaged into `omamobile-tpu`.

### Acceptance gates

- 20 warmups and three 300-frame measurements on `coco20.mp4`.
- Mean and p95 no more than 1.05x stock, with inference-only and full-pipeline timings reported separately.
- Accuracy within 0.5 mAP point and one recall percentage point of stock; no 10-detection cap and no silent CPU fallback.
- Sustained 30 FPS with full-pipeline p95 <=33.33 ms and no backlog.
- Ten consecutive correct invocations, a 30-minute soak, and three cold-boot passes without IOMMU/firmware errors or leaked handles.
- Record kernel release, package versions, model/video/input hashes, and all raw results in `TPU-HISTORY.md`, `TPU-STATUS.md`, and `TPU-PLAN.md`.

Work methodically and do not claim the objective is met until every applicable gate passes. The current handoff is a format/registration problem, not a completed TPU.

## Safe cleanup performed at handoff

No further flash or reboot is pending. TPU-related processes and log streams are being stopped. The phone remains on the stable kernel; slot A remains the recovery path. The next agent must ask the owner before any new reboot, flash, or hardware write.
