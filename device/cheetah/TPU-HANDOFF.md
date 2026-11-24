# Edge TPU handoff — 2026-11-23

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
