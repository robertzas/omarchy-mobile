<!-- SPDX-License-Identifier: MIT -->
# OnePlus 8T (kebab): direct HTA/NPU bring-up and optimization plan

Status (2026-11-22): **all remaining source-level offline work through HFI,
PAS authentication and attach preparation is complete and independently
reviewed. O3's kernel build passed, but its final boot image still requires an
approved stock `LIVE_DTB`. Exact stock firmware provenance, new HTA contexts,
and every device acceptance gate remain open.** The recorded build is
`7.3.0-rc6-omamobile-push1-g8d50231ca275`; later commits are provenance or
host-test-only. No device has been contacted and the CPU detector remains the
default. No Omarchy NPU
module, firmware, or QAIRT binary has run on kebab in this repository, and no
device was contacted for this work. The reference implementation is
experimentally functional but is **not fully optimized or production-ready**.
The kernel topic is `omamobile-kebab-npu`, based on `origin/omamobile` at
`26867fc4e826a03d1095341af50b6165d4ea5164`, with worktree
`~/omamobile-kernel/wt-kebab-npu` and output `~/omamobile-kernel/out-kebab-npu`.
The main port remains in this repository for an eventual clean PR to
`origin/main`; proprietary artifacts stay private and the CPU detector remains
the default.

Read [BRINGUP-M1.md](BRINGUP-M1.md) and CONTRIBUTING §3 first. Every device
step needs the human's explicit approval immediately before it runs. Every
hardware-affecting invocation must re-verify the pinned serial and independent
kebab identity; Linux-side changes must check `oneplus,kebab` on the same SSH
connection. Never trust only `kona`, `172.16.42.1`, a USB interface name, or an
mDNS hostname.

## 1. Goal and acceptance definition

The goal is the Snapdragon 865's dedicated Hexagon V66 HTA/NPU executing full
models correctly and efficiently under Omarchy, with reproducible builds,
private owner-supplied firmware, explicit backend selection, safe recovery,
thermal/power control, and an opt-in package. It is not merely a remoteproc,
HFI, QNN-initialization, or tiny-context demonstration.

Two status levels are intentional:

- **NPU functional:** N0-N12 pass. Firmware and HFI are healthy, the SMMU is
  correct, native ioctls and numerical tests pass, the full model runs on HTA
  without CPU fallback, and repeated execution/recovery is reliable.
- **NPU optimized/production:** N13-N15 also pass. Whole-model accuracy is no
  worse than the chosen reference, avoidable dispatch/copy overhead is removed,
  sustained latency and energy are measured, thermal/DCVS/idle power work,
  lifecycle and suspend behaviour are explicit, and the application/package
  integration is healthy. A slower or less accurate HTA detector remains an
  experiment and never replaces the CPU default.

Do not claim a TOPS figure from clock rates or MAC counts. Optimization is
measured on correct end-to-end results, including preprocessing, copies,
inference, and decode/NMS.

## 2. Sources and evidence

Path abbreviations:

- `P/` = the owner-supplied postmarketOS reference checkout;
- `K/` = this repository's reference DTS copies under
  `kernel/arch/arm64/boot/dts/qcom/`;
- `D/` = this repository's `device/kebab/`.

The audited reference worktree was commit
`a22cf8ecf228dae34ba6961c0eab026e03c4027c`, reported clean by the read-only
source audit. Its gitignored `pmaports/`, `pmwork/`, and `downloads/` trees and
all proprietary binaries were outside that audit. Runtime statements below are
**reference-reported results**, not independently reproduced Omarchy results.
[V] means checked in source; [I] means an inference or unresolved item.

Important reference commits:

| Commit | Relevance |
| --- | --- |
| `15915381b45d38d0a85bd8971165337fb63dc470` | `msm_npu` on mainline 7.2 |
| `edcc8c4f56f3aceba2ccf21030737f4069fb8a3a` | Firmware main loop and vendor HFI table |
| `9ea7163b1d08ee69ecf5569b53c56faf87d6d1e7` | PAS-authenticated NPU boot |
| `099e93c2a926a7cd1ffc89d9f7a4aaf682917240` | HFI command/reply round trip |
| `61125e1e899b01cfa34056629513cd8dfe0252ee` | First HTA context; execution not yet working |
| `95071ddf55b3f7c85fc68453ebdbf4a162458750` | Six-SID SMMU + 32-bit DMA; first 100 executions |
| `04afc6e9c42fcfc54049b323ecfa2c39363c65b7` | Shared dma-buf map refcounts and bounded graph |
| `0e2066de7d229a048779cae8ab36a55f5de44c05` | Core/CAL/DSP clocks; reported 46.1 ms result |
| `99e2402e627441019a7fa9b84e9e58826fd5976e` | Per-node wall diagnosis and QAIRT 2.52 restoration |
| `a22cf8ecf228dae34ba6961c0eab026e03c4027c` | Audited tip; enablement helper, not production integration |

## 3. What the reference actually proves

### 3.1 Successful architecture

The working route is direct QNN HTA on the dedicated NPU. It is **not** CDSP
FastRPC inference, SNPE, TFLite, or NNAPI.

```text
kebab mainline kernel / base DT
  ├─ CDSP remoteproc node (source of the AOSS QMP phandle, not inference)
  ├─ apps_smmu
  ├─ CMA dma-buf heap
  └─ reserved NPU firmware memory

npu-power
  GDSC/NPUCC + Q6SS PLL/RCG + core/CAL clocks + AOP npu_on vote
  + vendor six-queue HFI table in NPU TCM
    ↓
npu-pas
  npu.mdt + npu.b00..npu.b06
  → six bounded segment copies into reserved memory
  → PAS ID 23 init / mem_setup / auth_and_reset
    ↓
msm_npu attach=1
  live qcom,msm-npu node with six vendor stream IDs + 32-bit DMA mask
  → attach to running firmware → /dev/msm_npu → HFI transport
    ↓
QAIRT 2.52 HTA
  serialized context + native tensors → LOAD_NETWORK_V2 / EXEC_NETWORK_V2
  → HTA execution → native float outputs → detector decode/NMS
```

Source evidence:

- `P/docker/npu/driver/power/npu-power.c:17-165,190-327,345-422,425-533,582-706,720-873,884-967`
  programs the GDSC/NPUCC/Q6SS/AOP sequence and installs HFI before PAS.
  Current source selects DSP 600 MHz, NPU core 300 MHz, and CAL 600 MHz.
- `P/docker/npu/driver/pas/npu-pas.c:36-119,178-280,285-424` uses PAS 23 and
  six bounded segments into `0x8e300000`; it deliberately does not copy to raw
  ELF link addresses. Its stale header says five segments; the code handles six.
- `P/docker/npu/driver/src/npu_dev.c:164-188,576-731,1838-1960,2212-2438,2505-2588`
  creates the live node and forces 32-bit DMA. `P/.../npu_host_ipc.h` explains
  the 32-bit V2 ACO address in the ABI.
- `P/scripts/npu-load.sh:47-78` records the proven order: power/HFI → PAS/auth
  → `msm_npu --attach`. Its default non-attach sequence is an older experiment.
- `K/sm8250-oneplus-common.dtsi:215-218` reserves the board's 5 MiB `npu_mem`
  at `0x8e300000`. `K/sm8250.dtsi:3794-3890` describes CDSP/FastRPC, and
  `:4176-4181` describes `npu_noc`; neither is a complete NPU node or driver.
- `K/sm8250.dtsi:7066-7078` has an NPU thermal sensor and a 90 °C hot trip,
  but no useful NPU cooling map.

The six stream IDs recorded by the earlier local stub are
`0x1081/0x1082/0x10A1/0x10A2/0x10C1/0x10C2`, mask `0x400`. Confirm them against
`npu_dev.c` and the owner's vendor DT before building the static node. An IOMMU
group number (for example 31) is allocation-dependent and is not an acceptance
criterion.

### 3.2 Runtime evidence, with limits

`P/docs/BENCHMARKS.md` and the late NPU plan entries report:

- firmware attach and HFI loopback;
- 100 successful 1×1 context executions after the six-SID/32-bit DMA fix;
- 1×1 output correlation 0.998441 and YOLO head correlations
  0.967503/0.974496 after switching to native float output;
- full YOLO-Fastest execution and 12 persons decoded on one reference image;
- 19/19 batch/shape runs completing;
- final YOLO-Fastest latency around 44-46 ms/frame, approximately 267 µs/node,
  with 99.98% of time in accelerator execute;
- CPU NCNN yolo11n latency around 30.61-31.64 ms with more decoded detections.

The 300-frame corpus was 30 unique scenes repeated ten times. Correlation and a
person count are not mAP or production accuracy. The HTA and production CPU
rows also use different models/quantization paths, so they are application
comparisons, not same-model hardware efficiency measurements. The retired HTA
detector is not integrated into the reference's production NCNN/socket backend.

`--use_native_input_files` is essential in the recorded QNN route. The older
deprecated uint8 output interpretation produced near-zero correlation and made
working hardware look broken. Native output selection must likewise be explicit
and recorded from the exact QAIRT 2.52 command reference.

### 3.3 QAIRT/model route

The working userspace version is QAIRT `2.52.0.261104115025`, with Android NDK
r26d for the model-library step:

```text
ONNX
 → qnn-onnx-converter
 → qnn-model-lib-generator (aarch64-android)
 → qnn-context-binary-generator + libQnnHta.so
 → serialized HTA context
 → qnn-net-run + libQnnHta.so + native input/output
```

Relevant sources are `P/scripts/npu-chroot.sh`, `npu-qnn-hta.sh`,
`npu-enable-pmos.sh:153-210,213-259`, `npu-onnx-rewrite.py`, and
`npu-opcheck.py`. Required externally supplied pieces include the bionic
linker/libraries, `libdmabufheap.so`, `libQnnHta.so`,
`libQnnHtaNetRunExtensions.so`, the generator, `qnn-net-run`, and conversion
tools. QAIRT's `qcom,system` heap name is aliased to the mainline CMA `system`
heap. Check the staged backend byte-for-byte against the selected SDK: the
reference found a stale 2.44 backend could silently remain in its chroot.

The DLC path and the older CDSP/FastRPC skeleton path are not the successful
route. Do not import `cdsprpcd`, QNN DSP/SNPE skeletons, `npu-shim.c`,
TFLite/NNAPI components, or FastRPC compatibility patches as dependencies of
the direct HTA stack.

## 4. Why the reference is not optimized

1. **Graph/per-node execution dominates.** The reported model has 165 nodes,
   including 54 unfused activation nodes. Per-node cost is about 267 µs;
   halving MACs barely helps. A one-node execute costs about 12.2 ms. The
   useful optimization is Conv+activation fusion or another way to reduce
   firmware graph/dispatch/DMA overhead, not another blind resolution or clock
   sweep.
2. **Clocks are fixed/manual.** `npu-power` has no OPP table. `npu_dev.c` finds
   no `qcom,npu-pwrlevels`, leaving one power level; QNN `high_performance` and
   thermal states consequently have no meaningful level to select. Bus scaling
   and devfreq functions in `P/docker/npu/driver/compat/` are stubs.
3. **No idle power collapse or useful thermal control.** The AOP vote is not
   integrated with client-idle revocation, and thermal `max_state` is zero.
   There is no NPU energy benchmark.
4. **Polling and recovery are incomplete.** IRQ resources are `-1`; delayed
   work polls HFI every 5 ms. IPCC mailbox resources, subsystem restart,
   devfreq suspend/resume, and real error recovery are absent or stubbed.
5. **Lifecycle is experimental.** The live OF changeset is reverted on an init
   error but not normal unload. Power, PAS, and `msm_npu` teardown are not one
   coordinated device lifecycle. AOP vote failure is logged and initialization
   continues. Do not use `rmmod` as the default rollback.
6. **Provenance and tests are incomplete.** The `msm_npu` snapshot lacks a
   precise upstream revision manifest; the kernel package source is external
   and unpinned. No automated test executes the final model and validates its
   output/performance.
7. **The reference helper is not turnkey.** Its `verify` can return success
   after a non-timeout QNN failure, omits native input mode, performs no
   numerical assertion, and its `all` path omits required staging. Critical
   prerequisite checks only warn, and its test checks only the shebang.

Reported clock programming did improve about 108.3 ms to 46.1 ms, so the clock
sequence matters. Later DSP 600→1000 MHz, smaller resolutions, graph cuts,
ReLU substitution, and QAIRT 2.44 did not yield a usable production route. Do
not repeat that closed matrix without a new compiler/runtime hypothesis.

## 5. Target design

### 5.1 Reproduce first, then replace experimental interfaces

Use the direct `npu-power` → `npu-pas` → `msm_npu attach=1` order only as a
reviewed bring-up baseline. In parallel, turn it into maintainable kernel
interfaces:

- a real, initially disabled `npu@9800000` node and binding, with the six real
  `apps_smmu` streams, reserved memory, NPUCC/GDSC/regulator/AOP/LLCC resources,
  interconnects, and documented 32-bit IOVA constraint;
- no hardcoded SMMU phandle, arbitrary physical-address assumptions, or normal
  runtime-DT creation in the final implementation;
- upstream-style clock/power/PAS/HFI changes, with a static bring-up overlay
  used only to enable the reviewed node for one test boot;
- actual IPCC IRQs instead of 5 ms polling, followed by measured OPP/DCVS,
  interconnect votes, runtime PM, thermal cooling states, and ordered recovery;
- one owner for power/firmware/client lifetime. Fail deterministically on AOP,
  PAS, SMMU, or HFI errors. Unload/reload is disabled until its order is tested.

Do not read NPU registers with `devmem` or arbitrary debugfs dumps. The earlier
`npu-regs.c` probe checks CPC power first, but it is optional bring-up code, not
permission for userspace MMIO. Use kernel state, targeted debugfs status, and
logs instead.

### 5.2 Firmware and userspace stay owner-supplied

Extract `npu.mdt` and `npu.b00`-`npu.b06` from the exact owner's stock
firmware/recovery copy, read-only, into ignored `out/npu/` or private external
storage. `P/scripts/npu-extract-fw.sh` only stages already extracted files; the
Omarchy extractor must document and perform the actual read-only source step.
Never write or flash `modem_a`, and never commit firmware, QAIRT, Android
libraries, calibration data, or generated proprietary contexts.

Run `P/scripts/npu-fw-check.py` and port its synthetic ELF/source-contract
tests. Verify relocation flags, six segment bounds, reserved span, and hashes
before PAS. Store a local manifest of source build, file hashes, kernel commit,
module hashes, QAIRT/NDK versions, model/calibration hashes, and generated
context hash.

Use a root-owned minimal bionic chroot such as `/var/lib/omamobile/npu/` with
runtime state under `/run/omamobile/npu/`, not a user's home directory. No
stored sudo password, generic SSH target, or reference rootfs is part of the
port.

### 5.3 Build and test against one kernel

Start from `P/docker/npu/kebab-7.2.0.config` as a reference, not a replacement
for the Omarchy config. Review at least:

```text
CONFIG_QCOM_SCM=y             CONFIG_QCOM_MDT_LOADER=y
CONFIG_QCOM_AOSS_QMP=y        CONFIG_QCOM_LLCC=y
CONFIG_REMOTEPROC=y           CONFIG_QCOM_Q6V5_PAS=m
CONFIG_ARM_SMMU=y             CONFIG_ARM_SMMU_QCOM=y
CONFIG_IOMMU_DMA=y            CONFIG_DMABUF_HEAPS=y
CONFIG_DMABUF_HEAPS_CMA=y
```

Preserve matching CFI/BTF and the modules' kCFI/ftrace-padding build handling.
`CONFIG_QCOM_FASTRPC` belongs to legacy CDSP experiments, not direct HTA.
`CONFIG_OF_OVERLAY=y` is not required by the reference's explicit OF changeset
API, but the final static-DT design must not depend on that workaround.

Build `npu-power`, `npu-pas`, `msm_npu`, and the native musl ioctl probe from
the exact target source/config/toolchain. Qualcomm internal clock headers and
exported symbols are required. `vermagic` alone does not establish a match.

## 6. Offline gates (complete these before any NPU device action)

| Gate | Deliverables | Pass / stop condition |
| --- | --- | --- |
| N0 | Source/provenance audit | Exact `msm_npu` upstream source revision, licence/copyrights, reference diff, kernel base, and every imported file recorded. **Stop if provenance or redistribution rights are unresolved.** |
| N1 | First-light base and config | M1's guarded RAM boot is built; required config/resources reviewed; separate kebab-npu worktree/output; no unrelated remote processor enabled. Stop on mixed kernel/module trees. |
| N2 | Kernel/DT implementation and host builds | Three modules and probe build with no new `W=1` warnings; checkpatch and DT binding/DTB checks pass; six SIDs and bounded loader have tests; static node is disabled by default. Stop on hardcoded phandle, unbounded ELF copy, or missing failure handling. |
| N3 | Firmware/userspace/model manifests and host tests | Firmware ELF checker, SDK/backend hash checks, chroot link/heap checks, model/context generation, native CPU reference outputs, fake-SSH staging, and failure-propagation tests pass with no phone. Stop on missing files, stale backend, non-native validation, or a test that accepts QNN failure. |
| N4 | Reproducible attended tool and rollback | A reviewed tool exposes explicit `check`, `stage`, `load --phase power|pas|attach`, `verify`, and `benchmark` phases; every device invocation checks identity and requires confirmation; log streaming and a tested kebab watchdog/recovery path are ready. No autoload or default service. Stop if rollback is `rmmod` by guesswork. |

Port and extend the reference host tests: `test_build_npu_*`,
`test_npu_fw_check.py`, `test_npu_load.sh`, `test_npu_qnn_hta.sh`, and the
native probe build. Add tests for six segments, all six SIDs, map refcounting,
nonzero QNN exit status, missing staging, native output correctness, and no
phone access in every offline mode. The current Omarchy
`scripts/npu-enable-pmos.sh` deliberately exits 3 and is not that tool.

For N3, generate at least one simple convolution and one full-model context.
Keep the exact ONNX, preprocessing, quantization, calibration set, converter
arguments, native CPU outputs, and generated context in private, hashed input
and output manifests. The reference used only seven calibration images; use a
larger representative set and hold out a separate accuracy set.

## 7. Attended device runbook

The commands are intentionally phase-based interfaces to be delivered at N4,
not commands that exist today. No row is authorized by this document. Start a
laptop log stream before each load/execute row, verify identity in that same
invocation, and change only one thing per boot. Default rollback is to stop the
experiment and use the human-approved known-good reboot/recovery path, not to
unload coupled modules.

| Gate | Planned action | Expect / pass | Stop and rollback | Risk |
| --- | --- | --- | --- | --- |
| N5 | `kebab-npu check --device` (read-only) | Fresh kebab identity, exact kernel/config/module/firmware/SDK hashes, guarded root, no UFS/SMMU/oops errors, healthy thermal/power baseline | Any mismatch or missing backup/recovery path: no load; fix host inputs | Low |
| N6 | `kebab-npu load --phase power` | GDSC/NPUCC/Q6SS/core/CAL and AOP sequence succeeds; HFI table installed before PAS; targeted state reads show expected safe baseline clocks | AOP/clock error, unexpected reset, or any fault: do not continue to PAS; attended recovery | High |
| N7 | `kebab-npu load --phase pas` | PAS 23 authenticates exactly six bounded segments and firmware reaches its main loop | Hash/segment/PAS/watchdog error: stop; never retry with raw ELF addresses or another phone's firmware | High |
| N8 | `kebab-npu load --phase attach` | `/dev/msm_npu` attaches to existing firmware; all six SIDs bind through `apps_smmu` with 32-bit DMA; HFI loopback passes | Any context fault, missing SID, >32-bit IOVA, or HFI timeout: no QNN; attended recovery. Group number alone is not proof | High |
| N9 | Native GET_INFO/property and 100 map/unmap cycles | ABI/device info is sensible; shared mappings refcount correctly; no leaks/faults | Any mapping corruption, leak, or kernel warning: stop before inference | Medium |
| N10 | `kebab-npu verify --case conv1x1 --native-float` | Actual HTA LOAD/EXEC, correct shape/layout/quantization and predefined numerical tolerance against native CPU output; explicit zero CPU fallback | Nonzero exit, missing output, backend ambiguity, or numeric mismatch fails the gate; no false success from a Finished message | Medium |
| N11 | Full YOLO/native model validation | Both heads and final decode match the held-out reference within the declared accuracy budget; same preprocessing/threshold/NMS; representative scenes, not one image | Accuracy regression, wrong output order, or any fallback: stop and fix model/runtime before benchmarking | Medium |
| N12 | Repetition, fresh initialization, concurrency, and fault recovery | 1,000-iteration functional run and repeated cold starts pass; bounded memory; no SMMU/HFI/UFS/oops; ordered shutdown/reload or an explicitly safe reboot-only lifecycle is demonstrated | Any hang/fault/leak: end the run, preserve logs, use approved recovery; do not automatically reload | Medium/high |
| N13 | Controlled optimization and sustained thermal/power runs | Same-model p50/p95/p99 and energy improve without accuracy loss; real DCVS/thermal states and idle power collapse work; sustained soak has no unhandled throttle/fault | Never raise voltage/clocks without rail/thermal evidence. Stop on overheating, throttling failure, or power regression | High |
| N14 | Runtime PM and system suspend/resume | Client idle revokes votes/clocks; contexts resume or are rebuilt correctly; no baseline suspend regression | Do not test system suspend until kebab's own suspend plan is qualified; stop on any wake/storage failure | High |
| N15 | Opt-in package and real application backend | Explicit HTA selection, health monitoring, no silent fallback, CPU fallback only by user choice, clean smoke/update/reboot; production default only if §8's application gate passes | Any boot dependency, inaccurate/slower default, or failed update: package remains disabled and CPU stays default | Medium |

N0-N5 are read-only/offline except the explicitly approved staging writes to the
guarded Arch root. N6-N8 are the irreversible-execution-risk part of the NPU
bring-up even though they write no flash partition.

## 8. Optimization program and benchmark contract

### P0. Fix measurement before changing hardware

- Compare the **same ONNX/model and quantization** on CPU and HTA for hardware
  efficiency. Compare production NCNN yolo11n separately for the application
  decision.
- Separate process startup, conversion/context generation, context retrieval,
  first inference, accelerator execute, host dispatch/map/copy, preprocessing,
  and decode/NMS. Report p50/p95/p99/min/max after warmup.
- Use native float inputs/outputs for correctness. For application performance,
  use the final quantized path but validate it independently.
- Keep raw sanitized results with kernel/module/context/backend hashes, clocks,
  thermal readings, unique-scene count, and exact commands.

### P1. Reduce the proven per-node wall first

1. Implement/evaluate Conv+activation fusion in the converter/compiler, keeping
   full tensors and detection accuracy. The old ONNX rewrite duplicated branches
   but did not fuse these nodes.
2. Prefer whole-graph HTA execution. Do not use accuracy-losing graph slices as
   an optimization.
3. Reuse one persistent context and preallocated dma-buf input/output buffers;
   map once, avoid per-frame map/unmap and copies, and use native tensor layouts.
4. Profile firmware per-node execution against host HFI time. Investigate
   asynchronous request pipelining only after correctness and buffer ownership
   are proven. Batch only when the application's latency budget permits it.
5. Evaluate a newer/different QAIRT compiler/runtime as one controlled variable
   at a time. Do not silently mix backend, skel, generator, and context versions.

### P2. Remove host overhead and implement real power control

- Replace 5 ms polling with reviewed IPCC IRQs. This may reduce host latency and
  idle CPU use, but the firmware-side measurements say it will not alone close
  the 44 ms gap.
- Add real OPP/DCVS levels, interconnect bandwidth votes, thermal cooling
  states, and runtime idle that revokes the AOP vote and clocks. The initial
  600/300/600 MHz sequence is a baseline, not permission to overclock.
- Add NPU sensor/cooling-map integration. Measure before choosing passive trip
  points and verify that more than cooling state zero exists.

### P3. Application acceptance

Use at least 300 **unique**, representative held-out scenes across expected
lighting/motion conditions. Record tensor diagnostics where useful, but gate on
per-class precision, recall, mAP50/mAP50-95, and final decoded results with the
same letterbox/confidence/NMS.

For microbenchmarks, use documented warmup and at least 1,000 timed iterations;
repeat across fresh initializations. For the application, report end-to-end
p50/p95/p99, throughput, energy/frame, energy/correct detection, and thermal
soak behaviour. Compare external power-meter readings where possible; otherwise
use read-only battery voltage/current/temperature and all thermal zones with
their limitations recorded.

Adopt the reference application's conservative default gate: HTA replaces the
CPU detector only with **at least 2× CPU application speed**, no accuracy
regression, real camera/application integration, and stable thermal/recovery
behaviour. If that is not achieved, NPU functionality may still be recorded,
but the CPU remains default and the NPU is not called optimized.

Do not spend another cycle on DSP >600 MHz, resolution reductions, model cuts,
ReLU substitution, batch-16 anomalies, or QAIRT 2.44 unless a new measurement
or compiler change provides a specific reason.

## 9. Packaging and documentation rules

- Keep all modules/services blacklisted or disabled until N12; opt-in only
  thereafter. Default-on requires the relevant N13-N15 gates and a hang-safe
  start marker.
- Add an explicit application backend and `/dev/msm_npu` health reporting. Never
  silently claim HTA while running CPU.
- Keep generated contexts and SDK/Android files out of git; package only
  redistributable code, manifests with no private data, and extraction helpers.
- Record each hardware result here with date, kernel release, source/module/
  firmware/QAIRT/context hashes, and exact gate. Update `NOTES.md` and the device
  matrix only from those results.
- No reference distribution's flash/rootfs path becomes Omarchy's installer.

## 10. Current workspace and next actions

### Persisted state on 2026-11-21

- `BRINGUP-M1.md` was rewritten as an offline-first, identity-gated runbook.
  Persistent installation is blocked until guarded kebab tooling and recovery
  facts exist; the old raw-fastboot recipe is gone.
- This file is the authoritative NPU source audit and execution plan.
- `scripts/npu-enable-pmos.sh` is an intentional fail-safe placeholder (exit 3),
  not an implementation. `tests/test_npu_enable_pmos.sh` verifies that and is
  included in `tests/all`.
- `docs/DEVICES.md` links this plan, says NPU is unverified, and has its
  malformed POCO F3/OnePlus 13 table split corrected.
- Existing unrelated/uncommitted OnePlus scaffold changes were already present
  (`AGENTS.md`, device descriptor/rename, chainload files, kernel DTS copies,
  package files). Do not reset, stage, commit, rebase, or overwrite them.
- No device command, reboot, flash, module load, or hardware probe was run.

### Host checks already passing

- `tests/boot-method`
- `packages/omamobile-device-kebab/test/all`
- chainload Python/shell syntax checks
- `tests/test_npu_enable_pmos.sh`
- `git diff --check`, NPU stub/test shell parsing, and `bash -n tests/all`
- Full `tests/all`: pass on 2026-11-21. Its documented environment-dependent
  skips included the Docker end-to-end provisioning run, AOSP image fixtures,
  `dtc` overlay compilation, Node, and a root-image smoke fixture.

No kernel build has been run by this revision.

### Next actions in order

1. Complete N0: identify the precise `msm_npu` source revision/licence and pin
   the actual SM8250 kernel source rather than the reference's floating
   pmaports checkout. This is a hard blocker to code import.
2. Complete M1 O1-O4 and N1-N4 offline: minimal first-light kernel, reproducible
   direct-NPU modules/static DT, private manifests, model fixtures, and the
   identity-enforcing phase tool with fake-device tests. Re-run `tests/all` and
   the kernel checks after every relevant change.
3. Stop and hand the human the attended runbook. Do not execute N5-N15 until
   the prerequisites and per-step approvals exist. Do not claim a fully working
   or optimized NPU before the corresponding measured gates pass.

## 11. Offline execution evidence (2026-11-22)

### N0: complete for a clean, restricted import

- `npu/provenance.json` records the exact OnePlus `msm_npu` baseline
  `cad09e061ef6cf689a4a1e54d27562e0f042236a` on
  `oneplus/SM8250_Q_10.0`. Every imported-baseline and audited-reference Git
  blob, the `f1c104b…` to `a22cf8e…` 900-insertion/117-deletion delta, local
  compatibility headers, and licence notices are recorded.
- The reference SM8250 package is pinned to tag
  `sm8250-7.2.0_git20261010`, commit
  `3c5440e9dd3c3e3b5735ad8f1b22bdfd02c707d9`. The actual archive matches both
  SHA-256 `993203d3864fae0652171a5075965efa78e21867bc9c4ef05169e858004234a4`
  and SHA-512 `05df1589411d2817fecc403402f1dea2c405c5de102bf92e23089e430fc2c623702bd778fbea5b87f70ea02e9eff7f02a7de292f895d47ff40ae88dafdfbab58`.
  The exact NPU config and FastRPC reference patch are separately hashed; the
  Omarchy base is not confused with this reference source.
- All four repository DTS reference copies are byte-identical to that archive.
- Exact GPL-2.0 and Linux-syscall-note texts are in `npu/LICENSES/`, with
  SHA-256 values `8780e78a…` and `8e378ab9…` matching the kernel originals.
- The reference `npu-power` has a contradictory clock-source claim. Its
  unidentified `85e7774d…` clock blob matched none of the ten official OnePlus
  branches (all carry `7972284a…`). Reference `npu-power` and `npu-pas` are
  therefore excluded from import; only clean implementations and the
  provenance-locked `msm_npu` derivative are allowed. No unknown source is
  silently waived.

### M1 O1/O2/O4 and N1: offline pass; O3 image and hardware still open

- The minimal board DTS enables only GENI UART, USB2 peripheral/gadget, UFS
  behind the storage guard, and the bootloader framebuffer. Every remote
  processor and unrelated GPU/display/video block stays disabled. All stock
  reserved regions are preserved.
- The full first-light build completed with pinned clang 22.0.2 and the
  project's Android clang tree `111d4532e29c…`: release
  `7.3.0-rc6-omamobile-push1-g26867fc4e826-dirty`, `Image.gz` SHA-256
  `22765f616b956943480ea3aed390fbe082c800ed8f9b41b41199d748a860c5dd`.
  No BTF or kCFI is enabled in this base config, so reference-only kCFI flags
  were not injected.
- The static, disabled direct/PAS nodes use vendor resources: six SIDs
  `0x1081/0x1082/0x10A1/0x10A2/0x10C1/0x10C2`, each mask `0x400`, and IRQs
  364/366/368/365. The 5 MiB NPU reservation is
  `0x8e300000..0x8e7fffff`. Two new bindings validate these properties.
  The resulting base DTB SHA-256 is
  `df39d4254b378857005cb93746d91be15910c1eb89078153139927fae3036062`.
  A separately built, non-overlay attended image enables only the three NPU
  nodes and has SHA-256 `9c0a0cad4bf93892e936b8a740084d10b89c3f52f0eedea184b28f1adbd628`.
- `CHECK_DTBS=y W=1 qcom/sm8250-oneplus-kebab.dtb` passes. The only two DTC
  warnings are pre-existing unused address/size cells in the disabled SM8250
  DSI nodes; the initial board-reg and binding errors found during development
  were fixed and re-run.
- `tests/kebab-kernel.py` passes all seven static fixtures with
  `KEBAB_NPU_REQUIRE_NODE=1` and `KEBAB_NPU_ATTENDED_DTB=1`.
  `tests/kebab-chainload.py` passes six fixtures
  with real `dtc`. The new fixtures caught and fixed a leftover semicolon when
  removing extra memory nodes, and now reject non-kebab built/live DTs.

### N2-N4: implementation evidence and remaining blockers

- `tools/kebab-npu` provides offline `check`, attended `stage`, single-phase
  `load`, numerical `verify`, and post-N12 `benchmark` interfaces. Real device
  commands require a pinned serial SHA-256, explicit key/known-hosts/target,
  interactive confirmation, and per-connection compatible/model/serial checks.
- `tests/kebab-npu.py` passes 16 tests covering synthetic six-segment ELF
  bounds and relocation, missing/stale files, native numerical mismatch,
  non-native options, offline no-SSH behaviour, fake staging, phase order,
  identity failure, actual nonzero QNN exit status, and 1,000 timing samples.
  These are fake-device tests, not hardware evidence.
- QAIRT 2.52's own `qnn-net-run --help` in the existing converter container
  confirms `--use_native_input_files` and `--use_native_output_files`; the
  tool requires both and checks native float output against a CPU reference.
- The owner firmware passes the new bounded checker: six relocatable PT_LOADs,
  exact 5 MiB span, all split-file sizes and hashes. Mainline phdr-index file
  naming is used: b00/b01 are metadata, b02-b06 contain data, and phdr 7 has
  zero file size so b07 is correctly absent.
- N2 offline builds pass with one pinned Android clang 22.0.2 and no compiler
  warnings: `npu-power.ko` SHA-256
  `a3b8cad6f9aece26aadfe4a725260e4b3309a717054d8339853243ad05487fea`,
  `npu-pas.ko` `3758eb38ba0a3cb70cd0dcbbd3cb754b195203357ac4c5f7c6edbb9d03c0af7d`,
  and `msm_npu.ko` `a7fc40f823bc889ba1e6d10e1d5753c86f38f6a9fadfd5f4980a0cab555fb733`.
  The attach import has an exact 22-file kernel provenance manifest, with the
  native userspace probe packaged separately in the main port, no runtime DT
  mutation, no OF autoload alias and no default attach. The bounded PAS parser
  passes 51/51 native tests. Strict checkpatch has zero errors/warnings.
- The clean power module uses the permitted official 300 MHz PLL settings and
  NPUCC +0x28 for the audited DSP RCG mapping; it never maps 0x09800000 and
  holds both core/DSP resets for PAS. The PAS loader constructs the exact
  18,792-byte six-queue HFI table, checks power/version/idle/held-reset before
  any write, verifies reset release after PAS authentication, and polls main/log
  readiness. Synchronous probes and real `phase_result` paths prevent `insmod`
  from turning failures into READY markers. Three independent review passes
  found no remaining source-level correctness blocker; no hardware claim is
  made.
- N3 offline artifacts are under ignored `out/npu/`: exact QAIRT 2.52 backend
  and NDK r26d model libraries, a 32-file AArch64 chroot whose `readelf`
  dependency closure has no missing libraries, and private calibration/model
  manifests. The chroot source is OnePlus8T/KB2005 CP2A.260605.016 and is
  explicitly recorded as a custom owner runtime, not stock.
- The generated conv1x1 ONNX/library/CPU context runs in actual QAIRT 2.52 CPU
  with exact native output (8/8, correlation 1.0, zero error). This exposed and
  fixed an NCHW-to-native-NHWC fixture bug. The full two-head model was rebuilt
  with 16 unique calibration tensors, has 30 disjoint held-out tensors, and
  produces native uint8 outputs of 12,495 and 49,980 bytes with recorded
  quantization metadata. These are QAIRT CPU results, not HTA evidence.
- N3 is not accepted: exact stock firmware build provenance and new HTA
  contexts are missing. The x86 SDK has no HTA backend, so CPU contexts are
  never substituted for HTA contexts. The private firmware checker deliberately
  refuses `check`/`stage` until exact stock build and image hash are supplied.
- N4 fake-device tests verify supported clean-module parameters, static
  attended-DT status checks, executable staging modes, watchdog marker/log
  requirements, identity failures, phase ordering and numerical failures.
  Real watchdog, recovery, SSH and module behaviour remain untested. No phone,
  flash, module load, register write, staging write, or reboot has occurred.
- Final `tests/all` passed with the kebab package included, real `dtc`, and the
  kernel/NPU fixtures enabled. The untracked-file identifier/binary policy scan
  reported zero findings; generated `.ko` files and the native probe live only
  in ignored output directories, not the PR source tree. After removing the
  unused dynamic-device probe source, the 14 NPU and seven kernel fixtures were
  re-run successfully. No Git commit, stage, rebase, reset or push was made.

### Final offline boundary on 2026-11-22

- The complete kernel/Image/module/DT build is recorded at
  `7.3.0-rc6-omamobile-push1-g8d50231ca275`, with `Image.gz` SHA-256
  `70a68cbbd77b6065edd9b01fc7642f55077f4f650db92b1529beb37a0068868b`.
  Later commits only move userspace fixtures or record this build and do not
  change driver code.
- `tools/pr-check origin/main` passes. Full `tests/all` passes with the kebab
  package, 6 chainload, 7 kernel, 16 NPU/fake-device, 51 ELF and 64 HFI tests.
  Native probe and all userspace fixtures live in the main port; compatibility
  headers use standard kernel include paths.
- The real `tools/kernel-pr-check --build` reports policy pass, no checkpatch
  errors, **W=1 builds of all 10 touched kernel C files**, all **349 device
  trees with no new warnings**, and `dt_binding_check` on all four bindings.
  Its only failed check is the required human `Signed-off-by`; the human
  maintainer must supply that sign-off before publishing. No push was made.
- Remaining work needs external evidence or hardware: exact stock firmware
  build/image provenance, an approved stock `LIVE_DTB` and final boot image,
  then N5 identity/health, attended power/PAS/attach, HTA context generation,
  numerical/application acceptance and performance/battery measurements.

### N4 attended runbook (documentation only; nothing executed)

1. Complete stock build provenance and the private stack manifest, M1 O6/O7,
   and an independently verified kebab watchdog feeder/recovery test first.
   Create `/run/omamobile/npu/watchdog.armed` only after that feeder is actually
   running. Do not create the marker to bypass the guard. The tool also requires
   `/dev/watchdog` and a live identity-checked `dmesg -w` stream for every load,
   verify or benchmark phase.
2. Build `sm8250-oneplus-kebab-npu.dtb` into a separate attended boot image with
   the approved stock live-DT flow. It statically enables only power/PAS/attach;
   no runtime overlay or status write is supported. Boot it only after fresh
   human approval and the normal N5 storage/UFS checks. The base image keeps all
   three nodes disabled.
3. Supply an explicit root SSH target, key, known-hosts file and the 64-hex
   SHA-256 of the intended kebab serial. Each invocation prompts for a fresh
   exact confirmation and repeats compatible, model and serial checks on every
   SSH connection. Commands below are the interface, not approval:

   ```sh
   tools/kebab-npu --manifest out/npu/stack.json \
     --firmware-manifest out/npu/firmware/manifest.json \
     --ssh-target root@<explicit-kebab> --ssh-key <key> \
     --known-hosts <known-hosts> --serial-sha256 <64-hex> check --device

   # Add the same global device arguments to each separate invocation:
   tools/kebab-npu stage --case conv1x1
   tools/kebab-npu load --phase power
   tools/kebab-npu load --phase pas
   tools/kebab-npu load --phase attach
   tools/kebab-npu verify --case conv1x1 --native-float
   tools/kebab-npu benchmark --case conv1x1 --iterations 1000 \
     --n12-evidence out/npu/gates/n12.json
   ```

4. Stop at the first error, numerical mismatch, unexpected driver log, UFS/IOMMU
  error or SSH change. Do not unload/reload modules. Rollback is an attended
  reboot to the guarded base image or stock slot A chosen by the human, not a
  flash/reboot command from the tool. The HFI/PAS/attach source sequence is
  reviewed, but every hardware phase still needs its own fresh approval and
  preceding gate. Benchmarking additionally requires matching genuine N12 evidence; QNN
   `Finished successfully`, HFI loopback and CPU contexts never open that gate.

The fake-device environment is accepted only by tests. It cannot approve a real
device step and does not create a service, autoload rule, package default or
CPU-to-NPU inference switch.

## 12. Open technical questions

- Can the clean clock/PAS implementations reproduce the reference protocol
  without importing either excluded probe or its unidentified clock source?
- Which stock build/firmware and QAIRT context combination is reproducible on
  the owner's kebab, and which resources differ from the reference base DT?
- Can the final driver use static DT and real kernel clock/PAS/interconnect/IRQ
  interfaces without the reference's hardcoded phandle and fixed register
  module?
- Which compiler change fuses Conv+activation without losing accuracy, and how
  much of the 267 µs/node is firmware versus host/map/copy overhead?
- What are the safe OPP/voltage/interconnect levels and thermal limits from the
  exact vendor DT/firmware, rather than an experimental raised clock?
- Can unload/reload, runtime PM, subsystem restart, and system resume be made
  deterministic, or must the first functional release remain reboot-only and
  explicitly document that limitation?
