<!-- SPDX-License-Identifier: MIT -->
# Edge TPU (Janeiro) on cheetah: status

Updated 2026-12-02 (D8). Older entries (rev 1-267, R30): [TPU-ARCHIVE.md](TPU-ARCHIVE.md), detail in TPU-HISTORY.md.

## Current state (2026-12-02, D8): round trip 34 ms -> 12 ms; cold boot passes on omamobile-tpu 0.1.19

The detector's round trip was 33-41 ms while the TPU takes ~4.3 ms. Profiled on boot 3414c015 (detector
stopped and restarted around each harness, `tpu-hold` kept; scripts and numbers in
`logs/tpu/claude-20261202-sysmmu/d8/profile.txt`):

| stage | median |
| --- | --- |
| server Submit+Wait (`us` in the reply) | 4.3 ms |
| `TpuDetectionBackend.raw()` (pipes, copies, server) | 8.9 ms |
| `backend.infer()` (raw + SSD post) in the executor thread | 28 ms |
| ZMQ echo of a 270 KB frame / pipe of 270 KB / decode / encode | 0.8 / 0.8 / 0.15 / 0.35 ms |
| client round trip | 33-36 ms |

Two causes, both in the CPU half:
- **Cold cores.** Every request wakes the sidecar and the server after a sleep through the TPU wait; the
  scheduler put them on the little cores at their idle clock (schedutil). The same post-processing took
  2 ms in a tight loop and 10.6 ms right after a TPU request on the same outputs. Pinning the sidecar and
  server to cores 4-7 (A76 + X1): round trip 34 -> 11.5 ms (6-7 alone: 12 ms, no better).
  `omamobile-tpu-detector.service` now has `CPUAffinity=4-7` (the server inherits it).
- **NMS made ~300 small numpy calls** (one IoU row per selection; the model's score threshold is 1e-8, so
  all 1917 boxes are candidates). `ssd.py` now computes the IoU of the top 96 candidates as one float32
  matrix (the same elementwise ops, so the same bits) and walks it; past the block it suppresses the rest
  with the block's selections at once and goes on with the old row loop. On the D4 frames the 20th
  selection is at candidate 51 median, 59 max. Bit-exact: new = old on all 300 frames from the TPU, and
  300/300 = the CPU reference; a unit test compares it with the row loop at blocks 1, 7, 64 and 96.
  Mean after a TPU wait 9.6 -> 4.8 ms (unpinned).

`omamobile-tpu` 0.1.19 (both changes) built on the phone and installed with pacman (D6 recipe):
300/300 identical twice, mean 12.9 / 13.4 ms. Cold boot a346eee8 (`pkgboot-1.txt`): stack up after 80 s,
300/300 at mean 11.9 ms, detector restart kept tpu-hold, 300/300 at 12.6 ms, 0 IOMMU faults, 0 oops.
Uncommitted (the owner said not yet).

### Rules learned (D8)

- **Never run a bare `pacman` on this phone, not even `-Q`**: it reads the `[omamobile]` database and
  waits at "Import PGP key 5260322A…? [Y/n]" (an `ssh` without a tty hangs there; a "y" would import
  it). `/root/pkgboot.sh` called `pacman -Q` and hung the D8 cold-boot pass for 9 minutes before the query
  was killed (key not imported, checked with `pacman-key --list-keys`); it now reads
  `/var/lib/pacman/local`. Every pacman call: `--config /tmp/pacman-noomamobile.conf` (recreate after a
  reboot: `awk '/^\[omamobile\]/{skip=1;next} /^\[/{skip=0} !skip' /etc/pacman.conf`).
- Profile the CPU half on the phone, after a TPU wait: tight-loop numbers on a warm core understate it
  four- to fivefold.
- `omamobile-modem` on this phone has been skipped since 2026-11-28 (the bring-up latch: "never reached
  ONLINE"); reboots need no modem stop while that holds. Clearing it is the owner's call.

### Next steps (D8)

The goal is now TPU-PLAN.md "Goal": like-stock (S1-S7), then a clean PR. S1 (runtime power, no K1) first.

1. Commit when the owner says so (they said not yet on 2026-12-02).
2. The D6 list: a real Frigate with the `omamobile_tpu` detector, kernel prints/commits, the owner's
   `[omamobile]` key, boot-success (every reboot still lands in fastboot once).
3. Optional: the remaining ~8 ms (pipes and copies around the 4.3 ms TPU call: shared memory instead of the
   270 KB pipe write and the output read; `raw()` is 8.9 ms against 4.3 ms in the server); strip the absent
   nodes from `powerhint.json`.

## D7 state (2026-12-02): the TPU chroot is provisioned from the factory image; cold boots pass

The phone now runs a chroot built entirely by `tools/tpu-provision` from the owner's CP2A factory zip and
the public SSD model (186 files, 134 MB; the hand-built 992 MB chroot is kept on the phone as
`/var/lib/omamobile-tpu/chroot.prev-20261202-140215`, the first provisioned one as `chroot.prev-*` after it).
`omamobile-tpu` 0.1.18 installed through pacman (same recipe as D6). Uncommitted.

| boot | what | result |
| --- | --- | --- |
| 4534bc3c | first provisioned chroot, 0.1.17 | 300/300 identical, restart 300/300, 0 faults; **power HAL died at start** (rc 139) |
| 1eae0873 | props stub fixed, re-provisioned | 300/300, restart 300/300, 0 faults, power HAL up |
| 21aada0d | same, no change | 300/300, restart 300/300, 0 faults |
| 3414c015 | 0.1.18 (log cap) | 300/300, restart 300/300; after 6 min `pw.log` = 2,097,152 B (cap), power HAL alive, 300/300 again |

Graph compiled on the phone by the rebuilt `tpu-compile-a14`: `82809098…`, the validated one. The firmware
was byte-identical (no `.prev` written). `ssd-post.json` differs from the old one only in its
`source_model` label (old kept as `models/ssd-post.json.prev-d7`). Evidence: `logs/tpu/claude-20261202-sysmmu/d7/`.

Fixes found by the cold boots:
- **Props stub**: every unknown property read `"1"`, so the power HAL looked for `/vendor/etc/1`, aborted
  ("Invalid config") and segfaulted. The hand-built chroot hid this with a copy of `powerhint.json` named
  `vendor/etc/1`. `tools/android-props-stub.c` now answers `vendor.powerhal.config` = `powerhint.json`
  (one `lookup()` for both property paths). The detector worked without the power HAL too, so this is parity,
  not a correctness fix.
- **Log growth**: the power HAL retries nodes mainline lacks (`/proc/vendor_sched/*`, `devfreq_tnr`) every
  500 ms and asks the system manager for a thermal HAL twice a second: ~8.8 KB/s into `/tmp/pw.log` and
  ~250 B/s into `/tmp/smsys.log` (tmpfs, ~760 MB/day of RAM). The D5 soak had this unnoticed.
  `tpu-exec.py` takes `LOG_MAX` (daemons only: `RLIMIT_FSIZE`, SIGXFSZ ignored, later writes get EFBIG and
  the daemon runs on); the chain sets 2 MiB (`LOG_CAP`) for those two. omamobile-tpu 0.1.18.
- `tpu-provision` unpacks with `tar -m` (the phone's clock runs ~35 h behind: timestamp warnings).

Build side (laptop):
- `tools/extract-vendor-chroot`: new `edgetpu` profile (+ `SYSTEM_LIBS` support). Lists come from the
  memory maps of the running chain (`SP maps`, D6 boot). On `out/cp2a-factory/cheetah-cp2a.260705.006-factory-23d564ad.zip`:
  176 files, 131 MB (the hand-built phone chroot is 983 MB) in `out/vendor-chroot-edgetpu/` (the old 12-file
  extract was moved to `out/vendor-chroot-edgetpu.min-20261202`). util `90908694`, HAL `edf6abf`, compiler
  `a302ab50`, vendor service, Tachyon, libtachyon_core, vendor libbinder and bionic are identical to the
  phone chroot; firmware `/vendor/firmware/google/edgetpu-janeiro.fw` = `52c1ccc…` (= phone's active fw).
  **Differs from the phone chroot**: power HAL (phone has the documented IStats patch, `19dd2e4c`->`4b0a7e2c`;
  tpu-provision applies it), `system/bin/servicemanager` (phone `8a831ba4`, extract `a408abb4`) and
  `system/lib64/libbinder.so` (phone `5eff8e4f`, extract `1a53cc48`): the phone's system side has unclear
  provenance; the extract is one consistent CP2A build. The cold boots above pass with the extract's.
- Shims rebuild from `tools/android-*.c` with the **NDK 28.2 clang** (`/opt/android-sdk/ndk/28.2.13676358`;
  the bare Android clang has no bionic headers for the segv shim). 7/8 have the same exports/imports as the
  phone's; segv shim is built with crt (its header's recipe); lazysvc source is newer than the phone copy.
- `tpu-compile-a14` from the working-tree `tools/tpu-compile.c` **needs `-Wl,--export-dynamic`** (the compiler
  finds the memfd-backed `ASharedMemory_create`/`ashmem_*` through dlsym; without it: "Failed to create
  Android shared memory"). With it, on the phone (CPU only): graph `82809098…` = the validated one.
- `detect_raw.tflite` reproduces byte-exactly (`14c6a471…`) from the public `out/bench/coco_ssd.zip`
  (`detect.tflite` `e4b118e5`) with `tools/tflite-strip-postprocess.py`.
- `tools/tpu-detector-assets.py`: reads the PostProcess op's inputs from the flatbuffer and takes
  `--max-detections`; `--max-detections 20 detect.tflite` gives JSON identical to the phone's ssd-post.json.
- `tools/tpu-provision` (extract -> build shims/compiler/server -> power HAL patch -> model+assets ->
  MANIFEST; phone side: identity check, refuses a running stack, `chroot.new` checked against MANIFEST,
  old chroot kept as `chroot.prev-DATE` only with `--replace`, firmware to
  `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw` with `.prev-DATE` backup).

Provisioning hook (D7, done 2026-12-02): `tools/phone-provision --tpu MODEL.zip [--tpu-replace]` (cheetah,
needs the factory image) runs `tpu-provision` last; its dry run passes `--build-only`, so it never reads the
phone (tpu-provision's own `--dry-run` does). `TPU_PROVISION` is the test seam. Refusals tested in
`tests/phone-provision` (raven, `--tpu-replace` alone, `--skip-extract`, missing zip: before the phone or
tpu-provision is called). A real dry run (first install, stand-in NV sums, the CP2A zip) built the same tree:
186 files, 134M, firmware `52c1cccd…`, in 27 s. `packages/omamobile-tpu/README.md` says how to set it up and
run it.

### Next steps (D7)

Done or carried into D8 above (commit: not yet; latency: D8).

## D6 state (2026-12-02): installed through pacman; a cold boot passes from the package

`omamobile-tpu` 0.1.17 was built on the phone (`makepkg -f --nodeps`: `python-pydantic`, a
checkdepend, is not on the phone, so check() ran with the Frigate suite skipped) and installed with
`pacman -U` against a pacman.conf without `[omamobile]` (the phone's `omamobile.db.sig` is signed by
key `5260322A…`, which is in neither the phone's keyring nor `omamobile-keyring` 20261026: pacman
refuses every transaction, `-U` included, while that database is configured). Units installed, not enabled.

Cold boot b78c57c3 (same kernel and vendor files as D5), `logs/tpu/claude-20261202-sysmmu/d6/pkgboot-1.txt`:
`systemctl start omamobile-tpu-detector` -> stack active after 79 s; 300/300 frames identical to CPU
(round trip mean 41 ms); detector restart kept tpu-hold (same pid) -> 300/300 again (mean 19 ms);
0 IOMMU faults, 0 oops. The reboot landed in fastboot once as always (slot B, retry-count 1).

`packages/omamobile-tpu/test/all` now skips a Python suite whose modules (numpy, pydantic, pyzmq) are
missing and says so (CI's container has none of them); with them (a venv) 35 + 10 tests pass.

### Rules learned (D6)

- Read the serial for the fastboot gate with `sed -n 's/^androidboot.serialno = "\(.*\)"$/\1/p' /proc/bootconfig`
  and compare it with `fastboot devices` without printing it; it is now pinned in the gitignored
  `omamobile.local.conf` (`FASTBOOT_SERIAL`, which `bin/omamobile` also honours). A quoting slip once
  stored an error message instead of the serial.
- On this phone pacman needs `--config` without `[omamobile]` until the owner settles the key (below).

### Next steps (from D6)

1. Provisioning: fold the TPU chroot, the server binary and `ssd-post.json` into `tools/phone-provision`
   (owner's factory image; nothing from Google in the repo).
2. A real Frigate on the phone with the `omamobile_tpu` detector (adapter is in the package).
3. Latency: post-processing into the server or shared buffers; the TPU itself is ~5 ms.
4. Kernel: quiet the per-request prints; commit the series on `omamobile-tpu-20261202` (owner signs off).
5. Owner: the phone's `[omamobile]` database is signed by `5260322A…`; either that key belongs in
   `omamobile-keyring` or the phone's mirror points at a repository that isn't the project's. Not imported.
6. Boot-success (every reboot lands in fastboot once) and stock parity, as in D4.

## D5 state (2026-12-02): a packaged detector service; soak and three cold boots pass

Same kernel (`7.3.0-rc6-omamobile-push1-g982e599c9996-dirty`), stock CP2A firmware/HAL/util as D4.
The D4 path is now a service in `packages/omamobile-tpu` (0.1.17, not yet built or installed through
pacman; tested from a staged `./install` tree on the phone):

- **Inference server**: `tools/edgetpu-run.c` `TPU_SERVE=1` registers the graph once and answers
  framed requests on fd 3/4 (hello `TPUS`, request `TREQ` seq+len+frame, reply `TRSP` seq+status+us
  +raw outputs); outputs are sentinel-filled per request; a failed request ends the server. Per-call
  hook logging stops once ready (`TPU_SERVE_VERBOSE=1` keeps it). Built by `tools/tpu-build-client`
  (reproducible: `d1d1bfe6…`), installed in the chroot as `/vendor/bin/edgetpu-run-iova`.
- **SSD post-processing on the CPU** (`lib/omamobile_tpu/ssd.py`): TFLite_Detection_PostProcess's
  fast path in numpy. **Bit-exact to `post20.tflite` on all 300 D4 frames**; ~2 ms on the phone.
  Parameters and quantized anchors come from the model through `tools/tpu-detector-assets.py`
  (laptop, LiteRT) into `/var/lib/omamobile-tpu/models/ssd-post.json` (not in the repo).
- **Backend** `lib/omamobile_tpu/tpu.py`: owns the server process (started in the chroot by
  `spawn.py`, a fresh single-threaded launcher; bionic `LD_PRELOAD` never reaches a host process),
  checks the hello against the assets, one worker session per process, any failed/late reply kills
  it and the next request starts a fresh session. `omamobile-tpu-sidecar --backend tpu` serves it
  over the existing ZMQ protocol; the Frigate adapter is unchanged.
- **Units** (installed, not enabled): `omamobile-tpu-stack.service` (oneshot, RemainAfterExit:
  `omamobile-tpu-stack start` = identity check, spent-boot refusal, modules in the F8 order, the
  vendor chain + `tpu-hold`, compile `detect_raw.tflite` once on the CPU to
  `/data/omamobile-tpu/detect-raw.dgc0` in the chroot) and `omamobile-tpu-detector.service`
  (Requires the stack). The chain's processes live in the stack unit, so a detector restart keeps
  the boot's power-up. `tools/tpu-exec.py`, `tpu-chain-exec.sh` and `tpu-hold.c` moved into
  `packages/omamobile-tpu/stack/` (tools/ keeps symlinks).

Results (evidence `logs/tpu/claude-20261202-sysmmu/d5/`):

| check | result |
| --- | --- |
| backend direct, boot 681df0f1, 300 frames | detections identical to D4 TPU+post20 on 300/300; TPU 5.9 ms, post 2 ms (after the NMS fix) |
| ZMQ sidecar end to end, 300 frames | 300/300 identical; client round trip 15-55 ms (mean ~36 ms in a separate process) |
| **30-minute soak**, 10 fps | 18,000 requests, **0 mismatches** (every pass equal to the first), 0 errors, one worker session, p50 39 / p99 56.6 / max 85 ms, max 56 °C, server log 145 lines |
| **cold boot 1** (170f7dde) | stack 79 s from cold, 300/300 identical; detector restart kept tpu-hold, 300/300 again; 0 IOMMU faults, 0 oops |
| **cold boot 2** (8aac1427) | stack 80 s, 300/300, restart 300/300, 0 faults |
| **cold boot 3** (01be53ab) | stack 79 s, 300/300, restart 300/300, 0 faults |

Accuracy: the service's detections are byte-identical to the D4 candidate, whose mAP50 0.29999 /
recall50 0.300 equals the CPU reference (gates pass). Every reboot still landed in fastboot once
(slot B), cleared by the identity-gated `fastboot -s <serial> reboot`.

### How to run (staged, until the package is installed through pacman)

Phone prerequisites: the provisioned chroot `/var/lib/omamobile-tpu/chroot` (vendor files, shims,
`/vendor/etc/detect_raw.tflite`, `/vendor/bin/tpu-compile-a14`), the server from
`tools/tpu-build-client` at `chroot/vendor/bin/edgetpu-run-iova`, `ssd-post.json` from
`tools/tpu-detector-assets.py out/bench/post20.tflite`, and `python-numpy` + `python-pyzmq`
(the phone had no network and its `[omamobile]` key is unknown to pacman: the two Arch Linux ARM
packages and blas/cblas/lapack were fetched on the laptop and installed with `pacman -U` against
a pacman.conf without `[omamobile]`). Then `./install /root/omamobile-tpu-stage` from the package
source on the phone and `d5/coldboot.sh` (two transient units mirroring the packaged ones, then
`d5/check.py`). With the package installed: `systemctl start omamobile-tpu-detector`.

### Rules learned (D5)

- Never run the chain from the detector's ExecStartPre: its processes (tpu-hold) belong to the
  unit's cgroup, and a restart would drop the boot's power-up (K1). The stack is its own oneshot unit.
- `python -I` ignores PYTHONPATH: the launcher is run by file path, and it opens the log before
  chroot, so the log path is a host path.
- Python's `os.dup` returns non-inheritable fds; fd 3/4 must be `set_inheritable` before execve.
- In JavaScript edits, `String.replace` expands `$'` in the replacement (broke test/all once): use a function.
- A greedy NMS loop that visits every candidate in Python cost 8.6 ms per frame on the phone; step
  only through the active candidates (~20 numpy steps).

### Next steps (from D5)

1. Install through pacman: fix the phone's `[omamobile]` key (the repo database fails its
   signature check), build `omamobile-tpu` 0.1.17 on the phone (`tools/phone-install-package`),
   enable `omamobile-tpu-detector` only with the owner's yes.
2. Provisioning: fold the TPU chroot, the server binary and `ssd-post.json` into
   `tools/phone-provision` (owner's factory image; nothing from Google in the repo).
3. A real Frigate on the phone with the `omamobile_tpu` detector (adapter is staged in the package).
4. Latency: move the post-processing into the server or share buffers (the 174 KB score tensor
   crosses two pipes and ZMQ); the TPU itself is ~5 ms.
5. Kernel: quiet the per-request `vii-payload`/`domain lookup` prints; commit the series on
   `omamobile-tpu-20261202` (owner signs off). Boot-success (fastboot landing) and the stock
   comparison remain as in D4.

## D4 state (2026-12-02): full 300-frame detector workload on the TPU, accuracy identical to CPU

Boot 681df0f1, same kernel/firmware/HAL/util as D2. Chain **with** `tpu-hold` (`R=… NO_APP=1 sh
/root/tpu-chain-exec.sh`, no `NO_HOLD`), client with `TPU_NO_CLIENT_WAKELOCK=1`:

- Client 1: all 300 `coco20.mp4` frames (inputs byte-identical to `raw-post20-full300.json`'s
  `input_sha256`, 300/300): 300/300 requests, submit+wait min 3.68 / **mean 4.70** / max 13.27 ms.
- Client 2, a second process in the same boot: 30/30, mean 3.84 ms. **K1 no longer costs a reboot
  per client** while `tpu-hold` holds the power.
- Raw tensors 99.995 % bit-exact to CPU LiteRT (boxes max 1 LSB, scores max 3 LSB); after the
  shared `post20.tflite` the detections are **identical on 300/300 frames**.
- `tools/evaluate-detection-accuracy.py --enforce-accuracy-gates` on the TPU candidate
  (`out/bench/tpu-raw-post20-full300.json`): **mAP50 0.29999, recall50 0.300** (1800 TP / 6000 GT),
  equal to the CPU reference; gates pass.
- Evidence: `logs/tpu/claude-20261202-sysmmu/d4-compare.txt`, `d4-client1.log`, `d4-client2.log`,
  `d4.dmesg.full.log`, `d4/` (scripts, accuracy report).

D3 (boot 81be136f) failed at frame 176 and found the cause: the client's own extra wakelock
(`open()` hook in `tools/edgetpu-run.c`) kept the count at 1 when util released its wakelock on
idle, so the firmware context never closed, and util's re-sent setup was refused (firmware
`vii_handler_layer.cc:483 Setup is already done, yet received another setup command`, error 9).
With `TPU_NO_CLIENT_WAKELOCK=1` util's release/acquire closes and reopens the context
(CLOSE/OPEN_DEVICE) like on stock, and `tpu-hold` keeps the power so no second power-up happens.

### How to reproduce D4 (one fresh boot)

1. Fresh boot (lands in fastboot: prove `product=cheetah`, `fastboot -s <serial> reboot`).
2. Modules as F8 step 2 (trusty_* one by one, 30 s, gsa, 5 s, janeiro, 30 s).
3. `R=/var/lib/omamobile-tpu/chroot NO_APP=1 sh /root/tpu-chain-exec.sh` (starts `tpu-hold`;
   `/tmp/hold.log` must say `wakelock -> 0`).
4. Compile once per chroot (CPU only, no power-up):
   `R=… TPU_UID=0 TPU_GID=0 /root/tpu-exec.py run /vendor/bin/tpu-compile-a14 /vendor/etc/detect_raw.tflite /tmp/detect-raw.dgc0`
   (expect `82809098…`, 4,460,544 B).
5. `R=… TPU_NO_CLIENT_WAKELOCK=1 TPU_INPUT=/tmp/frames300.bin TPU_OUTDIR=/tmp/tpu-out300 TPU_REPEAT=1
   TPU_IOVA_ONLY=1 TPU_NO_TAGGING=1 TPU_INFER=1 TPU_TIMEOUT=300 PRELOAD=/system/lib64/liblogstderr.so
   TPU_UID=0 TPU_GID=0 /root/tpu-exec.py run /vendor/bin/edgetpu-run-iova /tmp/detect-raw.dgc0`
   (`/tmp/tpu-out300` must exist, mode 777). Any number of such client runs per boot.
6. Laptop: frames from `d2/cpuref.py MODEL coco20.mp4 300 DIR`, compare with `d4/cmpN.py DIR 300`,
   manifest with `d4/cand.py`, then `tools/evaluate-detection-accuracy.py --candidate …`.

### Rules learned (D1-D4)

- `Graph_GetInputTensor/GetOutputTensor` are `status (graph, index, TensorInfo **out)`.
- Service shape: `tpu-hold` takes the boot's one power-up; clients run without an extra
  wakelock (`TPU_NO_CLIENT_WAKELOCK=1`); util manages its own context. No `NO_HOLD=1`.
- util drops and retakes its wakelock between requests when the host side is slower than the
  idle timeout; each reopen costs ~0.8 ms (mean 4.70 vs 3.84 ms). A service that keeps requests
  back to back avoids it.
- The kernel log is too verbose for long runs (`vii-payload` / `domain lookup` per request):
  the 128 KiB ring keeps under a second of TPU activity. Quiet these bring-up prints before
  packaging.

### Next steps (from D4)

1. Package: a long-lived service (Frigate sidecar in `packages/omamobile-tpu/`) that starts the
   modules in the proven order, starts `tpu-hold` + the chain, compiles `detect_raw.tflite`
   on the phone once (CPU only) and serves frames through the util path; then the 30-minute
   soak and three cold-boot passes from the TPU-PLAN acceptance list.
2. Kernel: drop or rate-limit the bring-up prints; commit the series on
   `omamobile-tpu-20261202` (owner signs off).
3. Every reboot still lands in fastboot (slot B retry-count 1): look at `omamobile-boot-success`.
4. Stock comparison (TPU-PLAN acceptance) needs an approved slot-A runbook; not started.

## D2 state (2026-12-02): a real detector backbone runs on the TPU, output matches CPU

Boot c561176a, same fixed kernel and stock CP2A HAL/util/firmware as F8. `out/bench/detect_raw.tflite`
(`14c6a471…`, SSD MobileNet backbone, 63 ops, uint8 in [1,300,300,3], out boxes [1,1917,4] and
scores [1,1917,91]) was compiled **on the phone, CPU only** (`tpu-compile-a14`, no power-up) to
`/tmp/detect-raw.dgc0` (4,460,544 B, `82809098…`), byte-identical to the old "stock-large"
`out/tpu/graph-dgc0.bin`. Three `coco20.mp4` frames (300x300 rgb24, `frames.bin` `022a5629…`) x 10 passes:

- `RegisterGraphByBuffer` 0; tensor info read back: input 270000 B, outputs 7668 B and 174447 B
  (no padding; TFLite names and shapes).
- 30/30 requests OK; submit+wait **min 3.69 / mean 3.91 / max 5.05 ms** (CPU LiteRT 4 threads on
  the laptop: ~17.9 ms). One power-up, no IOMMU fault, only the known probe WARNs.
- Raw outputs vs CPU LiteRT: boxes 99.97 % bit-exact, all within 1 LSB; scores 99.99 % exact,
  max 3 LSB. Through the shared `post20.tflite`: **identical detections on all 3 frames**
  (20 each, same classes, box and score difference 0).
- Evidence: `logs/tpu/claude-20261202-sysmmu/d2-compare.txt`, `d2-client.log`, `d2.dmesg.full.log`,
  scripts and raw tensors in `d2/` (`cpuref.py`, `cmp.py`, `post.py`).

Client: `tools/edgetpu-run.c` `TPU_INPUT=<frames file>` mode (one input, up to 8 outputs; files
`TPU_OUTDIR/out<j>.bin`; `TPU_REPEAT`; outputs sentinel-filled). D1 (boot 99223d31) crashed
because `Graph_GetInputTensor/GetOutputTensor` are `status (graph, index, TensorInfo **out)`
(util 0xf3860/0xf38d8), not pointer-returning; fixed (`graph_tensor()`). Build: libc/libm/libdl
must link against `out/vendor-chroot-edgetpu/root/apex/com.android.runtime/lib64/bionic/` (the
`system/lib64` ones are dangling links); use the Android clang
`~/.cache/omamobile/toolchain/clang-r596125/bin/clang` (system clang 23 fails the lld step).
Run: as F8 step 4 with `TPU_INPUT=/tmp/frames.bin TPU_OUTDIR=/tmp/tpu-out TPU_REPEAT=10` and
model `/tmp/detect-raw.dgc0`.

Mini-graph provenance (F7/F8 question) is settled offline: `4e4ec8fc…` was compiled from
`mini-fc-u8.tflite` (U253), and "expected 6" is the u8 input `[37,0,0,1]` (`out/tpu/mini-fc-u8-input.bin`).

### Next steps (from D2; superseded by D4)

1. 300-frame run of `coco20.mp4` through the TPU + post20, then mAP/recall with the existing
   accuracy tooling against the CPU baseline (mAP50 0.300, recall 0.300).
2. K1: keep one power-up for many client processes (chain with `tpu-hold` instead of `NO_HOLD=1`),
   so a crashed client no longer costs a reboot and a service can serve requests.
3. Every reboot still lands in fastboot (slot B retry-count 1): look at `omamobile-boot-success`.
4. Package: an `omamobile-tpu` path (util-direct client, compile step, the Frigate sidecar) and
   publish the kernel commits on `omamobile-tpu-20261202` (owner signs off).

## F8 state (2026-12-02): the TPU runs inference and the results are correct

On the fixed kernel (`7.3.0-rc6-omamobile-push1-g982e599c9996-dirty`, kernel-2026.11.24 + TPU
series + PASID fix) with stock CP2A firmware/HAL/util and **no** address substitution, GDB or
kci_lowmem, `edgetpu-run-iova` (util-only path) registered the compiled mini FC graph and ran
seven inference requests in one power-up. Output pre-filled with 0xAA every time:

| input | TPU output | reference (uint8, zero points 0, round(0.01*(16a-8b+4c+8d)), clamp 0..255) |
| --- | --- | --- |
| 1,2,3,4 | 0 | 0.44 -> 0 |
| 37,0,0,1 | 6 | 6 |
| 100,0,0,0 | 16 | 16 |
| 156,0,0,0 (sent as -100) | 25 | 24.96 -> 25 |
| 50,206,25,10 | 0 | -6.68 -> 0 |
| 127,128,127,127 | 25 | 25.32 -> 25 |
| 0,0,0,0 | 0 | 0 |

7/7 match bit-exactly. The client's int8 expectations for the three negative-input cases were
wrong: `/tmp/mini-compiled.dgc0` (`4e4ec8fc…`, = `out/tpu/mini-fc-dgc0.bin`) computes the
**uint8** model, although its file name and `mini-fc.json` say int8. Provenance to settle:
compile `out/tpu/mini-fc-u8.tflite` and the int8 `mini-fc.tflite` with the on-phone compiler and
compare. Evidence: `logs/tpu/claude-20261202-sysmmu/f8-client.log`, `f8.dmesg.log`.

### How to reproduce (one fresh boot; one power-up per boot still holds, K1)

1. Phone on the fixed kernel; reboot lands in fastboot (slot B, retry-count 1): prove
   `product=cheetah`, then `fastboot -s <serial> reboot`.
2. `modprobe trusty_core trusty_ipc trusty_log trusty_virtio` (one by one), wait 30 s,
   `modprobe gsa`, wait 5 s, `modprobe janeiro`, wait 30 s.
3. `R=/var/lib/omamobile-tpu/chroot NO_HOLD=1 NO_APP=1 sh /root/tpu-chain-exec.sh`
4. `R=/var/lib/omamobile-tpu/chroot TPU_IOVA_ONLY=1 TPU_NO_TAGGING=1 TPU_INFER=1 TPU_CASES='37,0,0,1=6;100,0,0,0=16' TPU_TIMEOUT=90 PRELOAD=/system/lib64/liblogstderr.so TPU_UID=0 TPU_GID=0 /root/tpu-exec.py run /vendor/bin/edgetpu-run-iova /tmp/mini-compiled.dgc0`

Chroot state: stock CP2A HAL `edf6abf…` and util `90908694…` are live; the patched "provider"
pair is kept as `*.providerpatch`. Firmware `52c1ccc…` (CP2A, reports 895567958).
Client build (laptop, NDK 28.2): `clang --target=aarch64-linux-android35 -O2 -ffreestanding
-fno-builtin -fno-stack-protector -fPIE -pie -nostdlib -fuse-ld=lld
-Wl,--dynamic-linker=/system/bin/linker64 -L<dir with chroot libc/libm/libdl/liblog/
libedgetpu_util/libdarwinn_hal> -o edgetpu-run-iova tools/edgetpu-run.c -llog -lc -lm -ldl
-ledgetpu_util -ldarwinn_hal` (must show no TEXTREL).

### Rules learned (do not repeat)

- Never mix util's C API with the HAL's objects: `libdarwinn_hal.so` is self-contained; its
  VirtualDevice's vtable differs from util's (F2). Use util end to end
  (`DarwinnDelegate_CreateVirtualDevice`).
- util ABI (CP2A 90908694, verified by RTTI vtables): `AllocateBuffer(factory, MemoryOptions*,
  BufferOptions*, size, out)`; `Buffer_CopyFrom/CopyTo(buf, ptr, size, offset)`;
  `Buffer_MapToDevice(buf)` before submit; `Request_Wait(request)` after `Submit`. The factory
  offers no replicated memory on Janeiro; use the coherent option.
- The rev 100-267 physical-address workarounds are obsolete; `TPU_IOVA_ONLY=1` disables them in
  the client and `janeiro.vii_setup_rewrite` stays off.

### Next steps

1. Settle the mini graph provenance (above); then compile and run a real model
   (`ssd_edgetpu.tflite` / `detect_raw.tflite`) through the same util path with multi-output
   handling and a CPU reference.
2. K1: a second power-up in one boot is still refused; services must hold the device for the
   boot (or K1 needs a real fix in the GSA/AON power path).
3. Every reboot lands in fastboot (slot B retry-count 1, not marked successful): investigate
   `omamobile-boot-success` on this kernel before relying on unattended reboots.
4. Upstream/publish: kernel commits on `omamobile-tpu-20261202` (no Signed-off-by; the owner
   signs off), the client changes, and an `omamobile-tpu` package path that uses util directly.

## Fix verified on hardware (2026-12-02, boot 4)

Kernel `7.3.0-rc6-omamobile-push1-g982e599c9996-dirty`: kernel-2026.11.24 + the TPU series
(`~/omamobile-kernel/wt-tpu-20261202`, branch `omamobile-tpu-20261202`, tip `ddf80699f`; the
four fix commits are `166025d4f` iommu: samsung, `c48c1df3f` dts, `cd4def822` and
`ddf80699f` edgetpu). Built into `out-tpu-20261202`, pushed to slot B (images verified by
sha256; the previous slot B set is backed up read-only in
`~/omamobile-kernel/slotb-backup-20261202-g22583842/`). As before, the reboot landed in
fastboot once (slot B, retry-count 1) and `fastboot reboot` after the product check booted it.

- Load order as in Next steps 3: no hang. `janeiro.vii_setup_rewrite` reads N.
- `dmabuf-vii-test setup-request.bin` (dma-buf scratch at IOVA 0xfff00000, setup at
  0xffeff000): **rsp status 0, setup accepted**, firmware read the payload through VID 1.
- SysMMU 1cc40000 with the client attached: VM0_CTRL 1 / FLPT 0x899040 (default domain),
  **VM1_CTRL 1 / VM1_FLPT 0x90c900** (context domain), no faults. Clean power-down after.
- Probe WARNs at `iommu_set_fault_handler` (iommu.c:2061) and `__setup_irq` (manage.c:1503)
  are pre-existing (same on g22583842f), not from the fix.
- Evidence: `logs/tpu/claude-20261202-sysmmu/boot4-vii-test.txt`, `boot4.dmesg.log`.

### F1 (2026-12-02, boot 65b0ca24): first successful graph registration

Same kernel, fresh boot, CP2A firmware `52c1ccc…` (reports 895567958). Chroot
`/var/lib/omamobile-tpu/chroot` switched back to the **stock** CP2A pair: HAL
`edf6abf…` (was the patched "provider" HAL `1bc23aa…`, kept as
`libdarwinn_hal.so.providerpatch`) and util `90908694…` (was `c924a8…`, kept as
`libedgetpu_util.so.providerpatch`). Client `edgetpu-run-iova` = `tools/edgetpu-run.c` with
`TPU_IOVA_ONLY=1`, which turns off every kci_lowmem/physical/scratch substitution.
Chain: `NO_HOLD=1 NO_APP=1 tpu-chain-exec.sh`; then
`TPU_IOVA_ONLY=1 tpu-exec.py run /vendor/bin/edgetpu-run-iova halcall infer 25 /tmp/mini-compiled.dgc0`.

- Setup accepted from the HAL's own dma-buf IOVA 0xffeff000; scratch 0xfff00000 (1 MiB, stock size).
- **`RegisterGraph` returned 0; graph has 1 input and 1 output.** First registration ever
  (R35 got firmware error 3 with the graph substituted to physical 0x82f7c000).
- The client then aborted in `mini_inference` before creating the request:
  `Pointer tag for 0x…155c0 was truncated` (bionic heap tagging). A client handle bug, not
  the TPU. Next: F2 with `TPU_NO_TAGGING=1` and per-step trace lines.
- dmesg: one power-up, PASID 1 domain lookups only, no IOMMU fault. `logs/tpu/claude-20261202-sysmmu/f1-client.log`, `f1.dmesg.log`.

So the "empty DGD0", "selector 0" and error-3 conclusions of rev 128-267 were artifacts of the
untranslated context IOVAs: the stock compiler output registers as it is.

### F2 (2026-12-02, boot c4e86918): registration reproduced; HAL/util object mix found

`TPU_NO_TAGGING=1`: setup and `RegisterGraph` 0 again (1 in, 1 out). The client then died
inside util's `DarwinnApi2_BufferFactory_GetSupportedOptions` (scudo: corrupted chunk header).
Cause: `libdarwinn_hal.so` is self-contained (needs only libc/libm/libdl/liblog, exports only
`GetDarwinnHalFunctions`), so the `VirtualDevice` from HAL entry[3] (+8) is the HAL's own
static copy of the driver. util's C wrappers call its vtable slots (GetBufferFactory = slot
0xf0, factory GetSupportedOptions = slot 0x10); RegisterGraph happened to line up, the factory
slot does not. Do not mix util C API calls with HAL-created objects. Next (F3): the util-only
path (`DarwinnDelegate_CreateVirtualDevice`, RegisterGraphByBuffer, `TPU_INFER=1`).
Logs: `f2-client.log`, `f2.dmesg.log`.

### F3 (2026-12-02, boot a0a2583b): util-only device created, then a client ABI fault

`TPU_INFER=1` default path: `DarwinnDelegate_CreateVirtualDevice` returned 0 (spec 3 1 0 1,
`/dev/edgetpu`), setup sent from IOVA 0xffeff000 with the 1 MiB scratch at 0xfff00000. The old
default path then called `AllocateBuffer(factory, size, NULL, NULL)`, which faults at
size+4 (0x3004): NULL memory options are not accepted. F4 registers through the R30 helper
(replicated memory option + `AllocateBufferOptions(1,-1)`) and waits with
`DarwinnApi2_Request_Wait` after `Submit`. Logs: `f3-client.log`, `f3.dmesg.log`.

### F4 (2026-12-02, boot 9c019f09): util factory offers no replicated memory

Device created and setup sent as in F3; the client stopped at "no replicated memory option"
(no TPU command issued after setup). util's MemoryOptions is {u32 location, u8 coherent, u8
cached, u8 replicated}; F5 logs every option and falls back to the first.

### F5 (2026-12-02, boot 3c0a92c3): client ABI errors found by disassembly

Options offered: 0 {location 0, coherent 0, cached 1, replicated 0}, 1 {0, 1, 1, 0}. AllocateBuffer
faulted at size+4 again. From util (CP2A 90908694) with RTTI-located vtables:
`AllocateBuffer(factory, MemoryOptions*, BufferOptions*, size, out)` (driver2::BufferFactory
slot 0x20 = 0x191408 looks up the allocator from the MemoryOptions, HostBufferAllocator::Allocate
0x109ba8 takes (BufferOptions, size, alignment)); `Buffer_CopyFrom/CopyTo(buf, ptr, size, offset)`
(MallocBuffer 0x10d7f0/0x10d740 memcpy size bytes at offset). The client passed size first
and no size/offset to the copies. Fixed in `tools/edgetpu-run.c` and its host mock
(`tools/edgetpu-run-hal-buffer-mock.c` passes).

### F6 (2026-12-02, boot ec13ab03): util-only inference request reaches the runtime

RegisterGraphByBuffer 0 (1 in, 1 out), both buffers allocated, input copied, request created,
input/output added, Submit 0; the request then completed with "Buffer not mapped to device"
(util file.cc:272, "Failed To get device virtual address ... input buffer index: 0") and Wait
returned 9. Buffers need `DarwinnApi2_Buffer_MapToDevice` (util 0xf7584, no arguments) before
submit. A "Cannot down ref Graph when its ref-count is already 0" error followed; recheck once
the request succeeds. F7 maps both buffers and prefers the coherent memory option.

### F7 (2026-12-02, boot 14760df6): first complete inference request

Buffers mapped with `Buffer_MapToDevice` (input IOVA 0xffef6000, output 0xffef5000, coherent
option). Create, AddInput, AddOutput, **Submit 0, Wait 0, CopyTo 0**; the firmware got a
well-formed request (the vii-payload names both IOVAs) and completed it through PASID 1, no
fault. Output byte 0. `/tmp/mini-compiled.dgc0` (`4e4ec8fc…`) is `out/tpu/mini-fc-dgc0.bin`, the
**int8** mini-fc, whose CPU reference for [1,2,3,4] is 0 (`out/tpu/mini-fc.json`); "expected 6"
belongs to the uint8 `mini-fc-check`. So 0 matches but cannot tell a result from an untouched
buffer. F8: sentinel-filled output and several cases with nonzero answers in one power-up.

### F8 (2026-12-02, boot 4466a822): seven correct inferences

See "Current state" above. Log: `f8-client.log`.

## Root cause of the "physical address only" / error 9 blocker (found 2026-12-02)

The per-client IOMMU contexts were never programmed into the TPU SysMMU, so
the TPU read every client IOVA untranslated (as a physical address). Proven on
hardware: with a client at pasid 1, SysMMU 1cc40000 VM1_CTRL=0 and VM1_FLPT=0,
while VM0 holds the default domain. A 30-line client reproduces stock's setup
error 9 from a dma-buf IOVA with no HAL or GDB. Evidence:
`logs/tpu/claude-20261202-sysmmu/FINDINGS.txt`.

1. `iommu_attach_device_pasid()` skips `set_dev_pasid` when
   `dev->iommu->max_pasids == 0`: the janeiro node lacks `pasid-num-bits`
   and samsung-iommu never sets `iommu.max_pasids`.
2. `edgetpu_mmu_tpu_map_sgt()` built context mappings from `sg_page`/`length`,
   which `CONFIG_DMABUF_DEBUG=y` clears in an importer's table: dma-bufs mapped nothing.

Consequence: rev 100-267 workarounds (kci_lowmem, sync-path setup rewrite, GDB
physical substitution) and conclusions drawn from them ("empty DGD0", selector 0,
"one power-up per boot" may also relate) must be re-tested on the fixed kernel.

## Fix (uncommitted, `~/omamobile-kernel/wt-tpu-20261115`; copy: `logs/tpu/claude-20261202-sysmmu/pasid-fix.diff`)

- `drivers/iommu/samsung-iommu.c`: `iommu.max_pasids = MAX_VIDS` when `has_vcr`.
- `gs201.dtsi` janeiro node: `pasid-num-bits = <3>`.
- `edgetpu-google-iommu.c`: context map from `iommu_iova_to_phys(default domain)`.
- `edgetpu-device-group.c`: sync-path setup rewrite behind `janeiro.vii_setup_rewrite` (default off).
- `janeiro.ko` builds clean on host (`make M=drivers/edgetpu W=1`); full build not done yet.

## Next steps

1. Build (container image `omamobile-build:24.04` was rebuilt 2026-12-02 from `docker/`):
   `KERNEL_DIR=~/omamobile-kernel/wt-tpu-20261115 KERNEL_OUT=~/omamobile-kernel/out-tpu-20261115 bin/omamobile kernel && … modules && … initramfs && … images`.
2. Back up slot B images read-only first (the 2026-12-02 attempt wrote empty files: quoting bug), then `bin/omamobile push`.
3. Load order on the new boot: `trusty_*`, wait 30 s, `gsa`, `janeiro`, wait 30 s, then power up.
4. Pass: `/root/claude-tpu/dmabuf-vii-test /root/claude-tpu/setup-request.bin` → status 0, and VM1_CTRL=1 while attached.
5. Then run the stock vendor HAL in the chroot without GDB substitution and retry NNAPI compile/inference.

## Phone facts

- After any reboot the phone may land in fastboot (slot B, retry-count 1, not marked successful):
  prove `product=cheetah`, then `fastboot -s <serial> reboot` (script: `fb-reboot.sh` pattern in FINDINGS).
- Rebase on the newest stable kernel tag before anything ships (base is kernel-2026.11.15).
