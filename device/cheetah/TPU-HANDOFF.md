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
