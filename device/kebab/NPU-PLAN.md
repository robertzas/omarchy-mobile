<!-- SPDX-License-Identifier: MIT -->
# OnePlus 8T (kebab): direct HTA/NPU bring-up and optimization plan

Status (2026-11-24): **the reviewed power/PAS/HFI/attach implementation is
unchanged. The complete ONNX-to-CPU model pipeline reproduces offline; AArch64
code/data matches the accepted libraries under C collation, with only the
original GNU build ID unrecovered. Base modules, a byte-reproducible release
initramfs, the device package and a signature-verified offline rootfs are built.
The rootfs passes its smoke test and the qcom installer's fake-fastboot dry-run
and payload inspection. O3's final boot image still requires an approved stock
`LIVE_DTB` and a verified stock recovery; exact OTA build provenance is now
preserved, but stock Android is not restored or booted. A real 300-scene
application corpus, new HTA contexts, and every device acceptance gate remain
open.** The recorded kernel build is
`7.3.0-rc6-omamobile-push1-g8d50231ca275`; later commits are provenance or
host-test-only. The CPU detector remains the default. No Omarchy NPU module,
firmware, or QAIRT binary has run on kebab in this repository. A fastboot
candidate reported `kona` and unlocked but did not re-enumerate after an
approved identification reboot. The owner has confirmed that `kona` is a valid
OnePlus 8T identifier, so fastboot identity is accepted; the candidate is
currently absent and stock provenance remains unverified. The attached USB
gadget is a
non-target Pixel 7 Pro and was not queried or modified. The reference
implementation is experimentally functional but is **not fully optimized or
production-ready**.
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

## 13. Host-only reproduction and acceptance evidence (2026-11-23)

### Persisted-state revalidation and stronger offline gates

- The starting state matched the handoff: main port `fca33018`, kernel branch
  `omamobile-kebab-npu` at `89f11512e`, and audited reference
  `a22cf8ecf228dae34ba6961c0eab026e03c4027c`. `tools/pr-check origin/main`
  passed. Full `tests/all` passed with the existing kernel/build fixtures and
  the kernel-built `dtc`; this included 6 chainload, 7 kernel, 16 then-current
  NPU/fake-device, 51 ELF and 64 HFI fixtures. No kernel source was changed.
- The focused offline suites now contain 21 core NPU, 15 reproduction and 18
  application-acceptance tests. New gates reject a CPU backend or unbound
  context/input masquerading as HTA, NaN/infinite tolerances, extra or
  overlapping firmware PT_LOADs, stale segment/entry manifests, duplicate
  outputs, wrong native shape/dtype/quantization, and ambiguous benchmark text.
  Benchmark remains blocked because no real structured per-iteration producer
  or raw N12 evidence schema exists; fake logs cannot create a report. These
  remain host/fake-device tests, not hardware evidence. After all changes,
  full `tests/all` passed with the existing kernel fixtures and kernel-built
  `dtc`, and `tools/pr-check origin/main` passed again.
- `tools/kebab-npu fixtures elf-closure` checks the actual private chroot and
  QAIRT manifest together with `readelf`: all 32 ELF files are AArch64 ELF64,
  every interpreter is recorded, and direct/transitive `DT_NEEDED` dependencies
  close through normalized RPATH/RUNPATH and the explicit system/vendor paths.
  Sibling-only and non-ELF dependencies do not pass.

### Exact QAIRT CPU reproduction

`fixtures reproduce` starts from hashed model.cpp/model.bin inputs, builds into
two fresh directories, requires expected outputs even when a generator returns
zero, and compares both runs. It never calls `libQnnHta.so`, emits
`"backend": "QnnCpu"` and `"hta_context_generated": false`, and writes
`report.json` only after both runs match. The ordinary `fixtures` command stays
validation-only.

The successful host-only command used explicit private paths in this form:

```sh
tools/kebab-npu --manifest out/npu/model-fixtures.json fixtures reproduce \
  --qairt-root "$QAIRT_ROOT" --ndk-root "$ANDROID_NDK_ROOT" \
  --unwind-library "$HOST_LIBUNWIND" --host-cxx /usr/bin/clang-23 \
  --output-root out/npu/reproduction-cpu-20261123-final-verified \
  --target x86_64-linux-clang
```

The private, ignored reproduction contract pins QAIRT tree SHA-256
`b54da035cec5e7b36e4997f9f6366e5787bc5c28e5983f85b2c6e649325ca9b1`,
NDK r26d tree SHA-256
`095530d5b5e5cad25bac944821517f65bc65f2419f2261149b59b1f0e83f8af6`,
and system clang 23.1.5 binary SHA-256
`ca0d2f7fbe94836762f36c7e73292289bc4d5e4b9b5defc320ef0856259a2855`.
The kernel's separate pinned Android clang was not substituted: an attempted
x86 build with it correctly failed the exact-library gate. The final report is
`out/npu/reproduction-cpu-20261123-final-verified/report.json`, with private
manifest SHA-256
`cb380aa594c0cad378fb1524a4ccbc945fe228cca7c9fbd5ec437cd16edfaf58`.
Compiler/preload/flag environment is scrubbed and `en_US.UTF-8` collation is
pinned explicitly; forcing `C` changed GNU Make's object/link order and was
correctly rejected rather than accepted as the same binary.

Both clean runs produced these exact, byte-identical artifacts:

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| conv1x1 x86 `libmodel.so` | 43,224 | `930fcfe125301cb8a7bf1b881a34d11d038c285c7ee25fb24377719c41123fa0` |
| conv1x1 CPU context | 2,832 | `e1e10a9771e6274ccd2c6506e2baef63cfcfbf9215e1b240f93bd67c70ddd1df` |
| conv1x1 native float output | 32 | `9b666e082dcad9d8d633a740ff6764c122eed42259e122099fe521cd1cc9f05d` |
| full-model x86 `libmodel.so` | 1,028,872 | `3b0b9bf344ae1073d73e42115137b27684b0907f0fc12605919e3c43c7e95024` |
| full-model CPU context | 521,056 | `b060328e910a2e138f58a69bc9fec3fd14be830571c5684203a0935412cae686` |
| full-model stride-16 native uint8 head | 12,495 | `00f83b15a64b768796c57d58e726aefdbc4bdb41e83f083421f1233cf47ca190` |
| full-model stride-32 native uint8 head | 49,980 | `bafd88ec8914ea51ae45727157249113ba99a983e78e6e0cbab00fcabc0f1ae6` |

The two heads' QNN sidecars are hash-bound and checked for name, NHWC shape,
uint8 dtype and scale/offset. Native input and output layouts and quantization
metadata are unchanged. These are QAIRT CPU results only, not HTA contexts,
execution, accuracy, latency, energy, or application acceptance.

### Reproduction limits that remain explicit

- The accepted AArch64 libraries are **not reproduced**. The integrated gate
  preserved the failed outputs and wrote no success report. Conv1x1 produced
  `4b0c5baa46581a338bb32cc5910afd15b6f30c044378766075fad055381043bd`
  instead of accepted
  `b3fe73fbd9618662d0a939f89ee6bb34d468d7daf5d950ea9bfd2bbc317e88bf`;
  full-model produced
  `98a11909bbdce35bffe0b93a751037d1cdfa0ce76023963e555def6fcc6a61c3`
  instead of accepted
  `d87b31d0754ef52f7ee95c01d10f9d9d7d5ff747b41fc2350b940a9cbd2b438e`.
  Their `.text` hashes also differ, so this is not just a build-ID mismatch.
  The accepted binaries are not overwritten or rehashed to conceal the gap;
  any replacement candidate still needs the normal attended HTA gates.
- ONNX conversion was not run. The local SDK converter requires Python 3.12,
  while this host has Python 3.14.10 and no compatible converter container or
  pinned Python 3.12 interpreter. The reproduction therefore starts at the
  already hashed converter outputs and reports exactly
  `not run; hashed model.cpp/model.bin inputs`. It does not claim end-to-end
  ONNX reproducibility. The full model's original ordered 16-file calibration
  inputs were verified byte-for-byte against the offline reference set.
- Exact stock firmware build and source-image SHA-256 remain absent. The
  custom runtime is not stock evidence. `firmware check` still fails with
  `manifest lacks exact stock build provenance and image SHA-256`.
- No approved stock `LIVE_DTB` exists in the offline evidence. Existing
  base/attended/generated DTBs are not promoted to that role. No final
  qcom-abl `boot.img` was built, flashed, or booted.

### Application-acceptance harness, not an application result

`acceptance check` and `acceptance evaluate` now implement the offline contract
in `tools/lib/kebab_npu/acceptance.py`:

- at least 300 original scene IDs and unique source-image hashes, with
  annotations, dimensions, lighting/motion labels, explicit native
  dtype/layout/shape/quantization/preprocessing records, and owner approval of
  the canonical dataset hash (only the approval-reference field is excluded,
  avoiding an approval/document hash cycle);
- disjoint calibration and application scene IDs/source hashes even when
  native tensor hashes differ, at least 16 paired calibration scenes, and a
  hash-bound map to the selected model's actual calibration manifest. Each
  scene's native metadata must match the selected stack model;
- per-backend evidence manifests approved under the same canonical-hash rule,
  binding exact collection commands, stack/firmware/model/context/backend identities, raw per-scene
  outputs, normalized prediction hashes, timing logs, per-scene energy records,
  camera integration, a 30-minute instrumented thermal soak, and repeated
  cold-start recovery. The host proves consistency of those records; the
  owner's review is the explicit physical-collection trust boundary;
- original-image detections matched independently per scene, maximum bipartite
  matching within equal-score groups, per-class precision/recall, and 101-point
  interpolated mAP50/mAP50-95. Empty-ground-truth classes are excluded from
  mAP and reported as null rather than zero;
- separate same-model CPU and production-CPU roles. The adoption decision
  requires zero accuracy-regression allowance (a candidate cannot supply its
  own budget), at least 2x **end-to-end application** speed, real camera
  integration, thermal and recovery evidence, and recorded energy evidence.
  Accelerator-only timing is invalid. Missing evidence returns `incomplete`;
  insufficient speed or accuracy returns `keep_cpu`.

Synthetic descriptors test the schema and arithmetic, including rejection of
299 scenes and all matching/adoption edge cases. The production loader rejects
synthetic corpora/results. No real 300-scene corpus, annotations, HTA
predictions, end-to-end timings, energy measurements, or integration evidence
exists offline, so no application evaluation or adoption pass was produced.
The existing 16 calibration and 30 disjoint numerical held-out tensors remain
unchanged and were not relabelled as scenes. The CPU detector remains default.

No N5-N15 step ran. §13's Python and AArch64 code-generation blockers are
superseded by §14. Owner stock build/image evidence, approved `LIVE_DTB`, exact
historical build IDs and real curated application/device evidence remain open.
No phone operation is authorized by these host results.

## 14. Offline build closure (later on 2026-11-23)

### Complete model conversion and CPU execution

An isolated CPython 3.12.15 environment now runs the QAIRT ONNX converter
entirely offline. Its interpreter SHA-256 is
`708fefcd7df61b1327cb7b9740fafd42cb2f6cd1d387378892d4a28b7479fb78`;
the pinned isolated site-packages tree SHA-256 is
`b834fa2ee16252200a80f5214b1f84da4c284b1813b16b4b6f4d5e44ecc1631a`.
It contains only cached packages, plus a local compatibility shim for ONNX
1.23's removed `onnx.version.version` attribute and direct-interpreter
setuptools/distutils activation. Bytecode writes are disabled. Optional
ONNX Runtime/simplifier packages were not needed to reproduce these models.

`out/npu/reproduction-full-offline-20261123-v5/report.json` records two clean
complete runs with manifest SHA-256
`a62a81c2cb99cc2c593c21a883ebdec16d917bf0c474e8eceb82ca8f575254a5`.
Each run performs ONNX conversion, x86 model-library generation, CPU context
generation and native CPU inference. All libraries, contexts and output tensors
remain byte-identical to the accepted artifacts:

- conv1x1 `model.cpp` and `model.bin` are exact;
- full-model `model.bin` is exact;
- full-model `model.cpp` differs only in the command comment's `input_list`
  path. The accepted original is
  `/work/downloads/npu/qnn-model/calib224/inputs.txt`; all code, quantization
  values and other command fields are identical. Canonicalizing only that path
  produces SHA-256
  `d99432646bd258f5961979ea1e4a4fe61d1b6a35f03b58d29bfa994d4dc56256`.
  `exact_converter_outputs` is explicitly `false`; this is not presented as a
  byte-exact full-model source reproduction.

The Python runtime is now a solved offline dependency, not a reason to skip
conversion. No HTA context or execution was created by this work.

### AArch64 code/data identity and remaining build-ID provenance

The accepted Android libraries' code/data mismatch was caused by GNU Make
collation, not source or compiler differences. `LC_ALL=C` (or equivalently
`C.UTF-8` here) reproduces the accepted object order; `en_US.UTF-8` remains the
required x86 collation. The reproduction harness now selects locale per target
and pins `PYTHONHASHSEED=0`.

For conv1x1, the accepted library and C-locale candidate have identical bytes
in every section except `.note.gnu.build-id`. For full YOLO, the same is true:
`.text` and `.rodata` match, and a complete section comparison leaves only the
20-byte build-ID note. Candidate whole-file SHA-256 values are
`3daac048e22847632f27d17c3b590af3e45d2520436039fd508b2d1607f5a38a` for conv
and `8d69300e36b5a62d88641022ed0b5a756c9b868bad242a8cf52ffcaef46429a4` for
full YOLO. Accepted values remain
`b3fe73fbd9618662d0a939f89ee6bb34d468d7daf5d950ea9bfd2bbc317e88bf` and
`d87b31d0754ef52f7ee95c01d10f9d9d7d5ff747b41fc2350b940a9cbd2b438e`.
No build ID was copied or patched. The original pre-strip build directory and
absolute SDK include path are not recorded, so exact historical build-ID
provenance remains open, but code/data is no longer an unexplained mismatch.
Accepted artifacts were not replaced.

### Base modules and release initramfs built offline

`OMAMOBILE_HOST_MODULES=1` in `bin/omamobile` performs the same stripped
`modules_install` with the pinned host clang when the build container is absent.
The kernel `Image` hash was unchanged by installation. The resulting base
archive contains 1,812 modules and no external NPU modules (those remain in
`out/npu/kernel/modules/`):

- `modules-7.3.0-rc6-omamobile-push1-g8d50231ca275.tar.zst`
- 17,126,280 bytes, SHA-256
  `f4777fbea63f36ed861601b6d4efbd570d1c4ab6b38765aa856c542d0d87490c`.

`ALPINE_OFFLINE=1` now makes `tools/alpine-fetch.py` resolve cached APK
`.PKGINFO` records and the minirootfs installed database with no network calls.
It handles virtual provides, exact versions, dependency closure and ambiguous
or missing providers. The real 13-APK initramfs closure resolves successfully;
`musl-dev=1.2.6-r3` correctly fails against the minirootfs's `musl=1.2.6-r2`.
Four synthetic tests cover network prohibition, virtual/transitive dependencies,
duplicate versions, missing dependencies and filename metadata mismatches.

The release initramfs built twice with identical SHA-256
`3c0741b4ff8d41039663c9d4cf14a755ed44504ed08953c7c1e67e7ecd6b5870`
(6,620,009 bytes). Its 576 entries contain no builder SSH keys or dropbear host
keys, `init` matches `initramfs/init`, `etc/omamobile-ufs-rw` is exactly
`boot_b userdata`, and devmem/reboot-to/dropbear are AArch64. This closes the
release-initramfs part of O3 without a container or network.

### Device package

`packages/omamobile-device-kebab` now honors `CC`/`CPPFLAGS`/`CFLAGS` and
disables LTO and host stripping for its freestanding syscall wrapper. A clean
cross-build with `clang --target=aarch64-linux-gnu -fuse-ld=lld` produced an
AArch64 static reboot-to and all expected USB/sshd/systemd files:

- `omamobile-device-kebab-0.1.0-1-aarch64.pkg.tar.zst`
- 18,765 bytes, SHA-256
  `84fb37c5d205ac45a349169363a6d0e6ebc7d055c30c9fc43c36883e1905f89e`.

A local unsigned repository index was generated for offline validation only;
it is not a signed release repository.

### Remaining boundary

No approved stock `LIVE_DTB` exists, so `tools/dodge-chain pack` and the final
qcom-abl boot image were not run. A signed complete package repository and
verified offline rootfs dependency closure do not exist, and qcom release
installer/bundle support remains a separate source/review task. No rootfs,
release bundle, flash or device operation was fabricated. Real application
scenes/results, new HTA contexts and all N5-N15 hardware gates still require
owner evidence or the attended OnePlus 8T.

## 15. Chain, installer and shell integration (2026-11-24)

The final paragraph of §14 predates these chain and installer results and is
superseded only by this section.

### Reproducible synthetic chain image

The complete header-v4 chain was built and inspected with an explicitly
synthetic kebab `LIVE_DTB` fixture. This fixture is never an installation input.
Two independent direct chain builds are byte-identical at SHA-256
`45643bfa2ec0a82e5221e9c390336ab8b4652a0eed0cb177aeb47f5988e83bfd`.
Repeated `bin/omamobile images` builds are also byte-identical at
`b1ae336bad3ca1e8c45ea7f999aa1e533b532286b38582b3a9c2b7dedfea197b`; the
stage-2 `Image` used by that command differs from the direct development image,
so cross-invocation hashes are not conflated. Nine chainload tests cover real
stage-1 slot logic, DT transformation, complete payloads and offline refusal.

The embedded cpio contains the stage-2 `Image`, DTB, release initrd, cmdline,
slot suffix, live memory reg, busybox, kexec, musl and compression libraries.
The boot image has header v4, no external ramdisk, and no enabled UFS driver.
Absolute build paths and VDSO build IDs no longer change the image: stage 1
omits ikconfig and build IDs while retaining the nested-stage-1 marker guard.
`ALPINE_OFFLINE=1` and `OMAMOBILE_OFFLINE=1` forbid network/package downloads and
container pulls. `STAGE1_ROOT` requires `ALPINE_OFFLINE=1` and its tree digest.
`OMAMOBILE_HOST_CHAIN=1` selects the host-only path.

`images/TOOLCHAIN` now records clang, mkbootimg, `dodge-chain`, chainload/init,
stage2-dtb.py, descriptor, stage-2 Image/DTB/initrd, stage-1 config/cmdline,
stage-1 root and `LIVE_DTB` SHA-256 values. No DTB path or contents is exposed.

### Guarded qcom installer and bundle policy

`tools/install-phone` now has a descriptor-driven qcom path, without duplicating
its safety-critical write logic. It checks `FASTBOOT_PRODUCT=kona`, the unlocked
bootloader and exact images. Its complete write plan is only `boot_b` and raw
`userdata`; it then leaves the phone in fastboot with no `set-active` or reboot
until an attended, verified ABL slot-B boot procedure exists. It never claims
slot B booted, and has no sparse conversion, `AUTO_WRITE=yes` or Google
provisioning. Fake-fastboot tests cover dry-run, the complete write sequence,
the no-reboot boundary, wrong-product refusal, firstboot/key preparation and
absence of a boot updater. No real OnePlus 8T was contacted.

`tools/make-bundle` and `tools/bundle-manifest` reject qcom-abl, including its
actual unquoted descriptor syntax, so they cannot emit a Pixel-specific qcom
bundle. `tools/release` checks `LIVE_DTB` before the kernel build. A real qcom
release bundle/profile remains future work; the direct repository installer is
the only implemented qcom install path.

### Device package and shell board model

The device package installs `/usr/share/omamobile/device.conf`, declares
`provides=(omamobile-device)` and `conflicts=(omamobile-device)`, and has a real
compile/payload test for AArch64 static reboot-to, descriptor, mirrorlist,
network/SSH files and exact wants links. The final contributor-signed package
has SHA-256
`67a70d3fc2eccf90790af6d5292d5f8c9b7b480055f21b1b7216c47cddb91bd0`.
The local kebab contributor key signs it; no maintainer key was used.

The shell recognizes `oneplus,kebab`, `qcom,sm8250`, OnePlus maker and the
1080x2400/120 Hz panel. Setup-user records the normal scale 3 (360x800 logical).
The OWL tests pass under Bun, and the full setup-user suite passes. Fingerprint
fallback geometry is now read from `/proc/device-tree/compatible` and is used
only for `google,gs201-cheetah`; kebab does not inherit cheetah's sensor circle.
No new hardware service is enabled.

### Rootfs trust boundary reached without an image

`ALARM_OFFLINE=1` and a local file repository allowed the rootfs image setup and
package installation to run offline. The device package is signed with the
existing kebab contributor key. All 1,094 intact package archives were checked;
only `mise-bin-2026.11.7` was corrupt and was excluded. A trusted-signature
audit then validated only 95 of 1,094 archives. In particular:

- many Arch Linux ARM packages require signing subkey
  `77193F152BDBE6A6`, which is absent from the cached Arch Linux ARM public
  keyring and `alarm-builder.asc`;
- published Omarchy Mobile packages, including the shell, use signer
  `92673F1ED54C9977` (primary fingerprint
  `5260322A6183EC4052BB5F0992673F1ED54C9977`), which is absent from the current
  trusted Omarchy Mobile keyring.

No unknown public key was imported and no untrusted package was resigned. The
remaining package cache therefore cannot produce a verified rootfs. There is
no rootfs image or release bundle. Advancing it requires owner-approved,
updated public-key evidence (or a complete package repository with signatures
verifiable by the existing trusted keys), not a device.

All remaining implementation work now needs either that external evidence, an
approved stock `LIVE_DTB` and stock build/image hash, real application evidence,
or the attended OnePlus 8T. The NPU is still not working or verified on this
port; N5-N15 and every hardware feature gate remain open.

## 16. Verified offline rootfs (later on 2026-11-24)

### Trusted-key correction and package provenance

The rootfs trust blocker in §15 was re-evaluated with `gpgv` and binary,
dearmored copies of the existing public keyrings. The full Arch Linux ARM Build
System fingerprint `68B3537F39A313B3E574D06777193F152BDBE6A6` is already pinned
in `tools/lib/alarm.sh`, present in the cached `alarm-builder.asc`, and present
with ownertrust in the cached, signed `archlinuxarm-keyring-20240419-2` package.
The earlier 95-of-1,094 audit omitted this signer. Independent verification
accepted 992 Arch Linux ARM archives with it; no key was imported.

Seven archives still require the absent Omarchy Mobile signer
`92673F1ED54C9977` (primary
`5260322A6183EC4052BB5F0992673F1ED54C9977`). They and the original audit and
repository metadata are preserved under `out/kebab/review/rootfs-20261124/`.
The seven archives were quarantined, not imported, trusted, re-signed or used.
The final repository audit is `out/kebab/review/signature-audit.json`: all 1,087
remaining archives verify, comprising 992 Arch Linux ARM, 53 Omarchy, 38
Omarchy Mobile release-signed and four contributor-built packages. The corrupt
`mise-bin-2026.11.7` archive remains excluded.

The four contributor-built packages are the previously reviewed kebab device
package plus:

| Package | Exact source | Native checks | SHA-256 |
| --- | --- | --- | --- |
| `omamobile-shell-0.2.100-1-any.pkg.tar.zst` | current working tree, including kebab identity, scale 3 and cheetah-only fingerprint fallback | 150 | `aecfc58d4bd5694bb58031b6a0a5c8540b2ca98d7614429b20eddd0137e7cbe9` |
| `omamobile-omarchy-0.1.49-1-any.pkg.tar.zst` | local Git commit `62b1c5aa8959b32562e58d81c47bd19bf5fcb974` | 244 | `fcafa9c473834eef5ad7984e2926417dc3c4f62240d5f33ec0bffbc88c182d1d` |
| `omamobile-firstboot-0.1.4-1-any.pkg.tar.zst` | local Git commit `41ad322c` | 13 | `2284e35d8df301f37adbcb40ae23384030d8cf729df20b0255baed862a5066d7` |

The 0.1.49 test-only source copy is preserved in the review directory. Its QML
check reports a `qmlformat` failure already present in Omarchy's pristine
`Background.qml` and fails only a newly introduced parse error. This does not
bypass a runtime patch or QML check: all 30 runtime patches applied with
`--fuzz=0`, all 16 touched QML files passed the regression-aware gate, and the
complete native updater suite passed. Building in the AArch64 container was
also attempted, but its environment-specific updater failure was not hidden or
used to skip checks. An earlier same-version shell cache/signature collision
failed closed and was removed before the final isolated-cache build.

### Rootfs artifact and inspection

The final build used `ALARM_OFFLINE=1`, the verified combined repository and an
empty isolated pacman cache under the review directory. No network access was
used. The resulting artifact is:

- `out/kebab/omamobile-rootfs-kebab-2026.11.24-aarch64.img.zst`
- 6,753,368,897 bytes compressed; 16,307,453,952 bytes uncompressed;
- SHA-256
  `85c62586149ffb5d60d201784ec573b1092e412cd0508a458544e1070c683bad`;
- companion `.img.zst.sha256` and `.MANIFEST` files.

The image contains 12,284 MiB of installed files in a 15,552 MiB ext4
filesystem. `tests/rootfs-smoke` passed: checksum, ext4 label and structure,
locked root-only account, trusted keyrings, repository order and local channel,
firstboot/SSH/network/SDDM units, matching device package and kernel modules,
all 30 Omarchy patches, lock PAM, voice and messaging payloads, no modem at
boot, no per-machine state, and no vendor or per-phone data. The manifest names
`omarchy 4.5.0-3`, `omamobile-omarchy 0.1.49-1`, `omamobile-firstboot 0.1.4-1`,
`omamobile-shell 0.2.100-1` and `omamobile-device-kebab 0.1.0-1`, with no
allowed-missing packages. An independent SHA-256 check and `zstd -t` also
passed.

This is a verified host-built rootfs, not a boot or installation result. No
approved stock `LIVE_DTB` or exact stock build/source-image SHA-256 appeared,
so no final qcom-abl image was built. The synthetic chain image was not used as
an installation input. No real installer dry-run was invoked: it requires the
final boot image and reads attended fastboot identity variables even with
`--dry-run`. The already passing fake-fastboot tests do not remove those gates.
No phone was contacted, and real application evidence, new HTA contexts and
N5-N15 remain unchanged and open.

## 17. Real-rootfs installer inspection and identity-first device boundary

### Verified rootfs through the qcom dry-run

The verified rootfs was subsequently exercised through `tools/install-phone`
in repository mode using the existing fake-fastboot method, not a real device.
The boot input was a newly created, explicitly non-installable test fixture;
the synthetic qcom chain image was not promoted to an installation input.
Reports and logs are under `out/kebab/review/installer-20261124/`.

The dry-run verified the real rootfs checksum and matching module release,
wrote and checked a local personalized copy, removed that copy, and sent only
`devices` and `getvar all` to fake fastboot. Its exact plan was `flash boot_b`
and raw `flash userdata`, then remain in fastboot: no slot activation, reboot,
sparse conversion, provisioning, other partition or real phone operation. A
full fake run then
retained the local userdata copy. It has SHA-256
`41688ea2a64ff6ed66a7fa321ace9461419f83991423dbba89782e85133729ea`, differs
from the pristine rootfs only by the test personalization, and passes `e2fsck
-fn`. Read-only `debugfs` inspection verified the root-only fake firstboot
configuration and SSH key, exact kebab descriptor, OnePlus/SM8250 shell model,
cheetah-only fingerprint fallback, normal phone scale 3, and absence of the
qcom-inapplicable automatic boot updater. The standalone installer suite also
passes all legacy and qcom tests. This is installer and payload evidence, not
an installation or boot result.

### Correct target is not attached

Hardware enumeration on 2026-11-24 found no OnePlus 8T over USB ADB, fastboot
or wireless ADB. The one attached USB multifunction gadget identifies itself as
**Pixel 7 Pro (M1)**, not OnePlus 8T. It was not queried over SSH, reset, flashed
or otherwise modified, and its serial and network identifiers are confined to
ignored private review files. A wireless ADB candidate was also read-only
identified as non-target (`ceres-aw`, platform `ceres`, model `JT215M-H01`) and
disconnected; it was not modified. No OnePlus 8T identity could be established,
so no stock capture,
`LIVE_DTB` extraction, bootloader query, installer run or device gate was
attempted. Every later hardware operation must again enumerate attached
devices, pin commands to the selected serial, and require two independent
OnePlus 8T identifiers; the non-target gadget's USB/IP address is not evidence
of the correct phone.

### Optional build-ID provenance remains unresolved

The preserved C-locale Android candidates differ from their accepted libraries
only in the 20-byte `.note.gnu.build-id`. Two additional bounded namespace
probes remapped the SDK, NDK and accepted model inputs read-only, disabled
network access, and wrote only to the candidate directory:

| Case | Candidate build directory | Candidate SHA-256 / build ID | Result |
| --- | --- | --- | --- |
| conv1x1 | `/work/downloads/npu/qnn-model` | `9b66ecb902af6f56dba05b524ed5342d3af5afcb0075f9cce7ec624b002a9c85`; `435a70f8b5744ae543ef7a16e0dfa79e0bc3c5b1` | code/data match, not the accepted build ID |
| full_yolo | `/work/downloads/npu/qnn-model/lib-yf224-q8` | `134c455c8956ddffb866848b0266e4bd37edebd1f7012fbd5fe721c2ddae3ac7`; `5ef87247936113c385494d814ec70776412129ee` | code/data match, not the accepted build ID |

The full model's historical directory exactly supplies its accepted converter
inputs, but its older `libyf224_full.so` is code-different, so that directory
does not prove the accepted library's link path. No exact historical conv
source directory was found. These are negative provenance results, not a reason
to replace accepted libraries or guess more paths. The optional original
pre-strip build directory or SDK include path remains unknown. Details are in
`out/npu/probe/build-id/report.json`.

The verified rootfs and offline installer work are complete. Further progress
now requires the correctly identified OnePlus 8T for stock provenance and
hardware gates, or new owner-supplied provenance/application evidence.

## 18. Independent-review fixes and revalidation

An independent read-only review of the 37-file integration found three concrete
source defects and a policy issue. They were corrected before the local commit:

- **Qcom cannot reboot into an unselected slot.** The initial qcom installer
  wrote `boot_b` and `userdata` but did not select B, then rebooted and falsely
  claimed B would boot. It now performs only those two writes, leaves the phone
  in fastboot, issues no slot switch or reboot, and requires an attended,
  verified ABL slot-B boot procedure. Legacy devices retain their existing
  activation/reboot path. The complete installer suite and the real-rootfs fake
  dry-run/full-run were repeated. The new safe logs contain only `getvar` and
  the two fake writes; the retained image passes ext4 and has SHA-256
  `41688ea2a64ff6ed66a7fa321ace9461419f83991423dbba89782e85133729ea`.
- **Offline Alpine constraints now use apk semantics.** The resolver implements
  apk's token parser, prerelease/post-release ordering, leading-zero handling,
  letter components, commit hashes, revisions, invalid-version refusal and
  fuzzy-prefix constraints. Eight offline tests cover dependency resolution and
  these cases. A differential check against the checksum-pinned minirootfs's
  apk-tools 3.0.8 matched all 289 pairs in a 17-version matrix. In particular,
  `1.0_alpha1 < 1.0`, so a prerelease cannot satisfy `>=1.0`.
- **Host-chain tools and provenance are pinned.** Host-only stage-1 builds put
  `CLANG_DIR/bin` ahead of ambient tools before invoking the compiler and record
  the resolved clang and real linker. The mkbootimg selection now records the
  actual executable or tree-local script, plus Python when used; `bin/omamobile`
  requires these records instead of hashing a possibly absent ambient command.
  A fresh single-job build with pinned clang 22.0.2 and an incremental rebuild
  both pass. A first parallel test failed during compilation, so the successful
  complete build and its log are the provenance fixture. An end-of-file parser
  message came from editing the script while Bash was reading it; the unchanged
  current script passes `bash -n` and the incremental rebuild. These failures
  are not hidden or represented as successful test runs.
- **No account-identifying absolute paths remain in new source lines.** The
  documented cache and test defaults use `$HOME`/`~`, and the rootfs/device
  status text was refreshed.

The fresh direct synthetic chain image has SHA-256
`4c914bee386e87e98bc3fcdc31038af7393c68ef84df437153fcf91be3439911`; an
incremental rebuild retained that hash. The new tree-script/pinned-tools
integration regression passes. A separate staged `bin/omamobile images` run
produced synthetic image
`22ad52a67862f648ecc94476401fcf90f16e2823b6d7205a5f0c465e8800b6ea` and a
complete `TOOLCHAIN` naming the tree-local script, its Python interpreter,
pinned clang and pinned linker, with no empty-input hash. Evidence is in
`out/kebab/review/chain-provenance/`. These remain synthetic host fixtures,
not stock-backed or installable qcom images.

At the review-fix validation point, no OnePlus 8T was available over USB ADB,
fastboot or wireless ADB. The USB gadget is a non-target Pixel 7 Pro; the
wireless candidate reported
`ceres-aw`/`ceres`/`JT215M-H01` and was disconnected after read-only
identification. Neither non-target device was modified. The final boot image,
stock capture, real installer dry-run and all hardware/NPU gates therefore stay
blocked on the correctly identified target phone.

## 19. Committed-tree validation and the final hardware boundary

After the `887c4c05` integration commit, the full `tests/all` suite also passed
from an isolated copy of that commit with no `out/` directory and no
`kernel/arch/` references. A plain archive's first run stopped only because
`tests/stage-boot-files` requires `git ls-files`; attaching Git metadata
read-only and confirming the isolated tree matched HEAD removed that harness
limitation. The complete suite then passed, including 10 chain and eight Alpine
tests. No original working-tree source or untracked reference was needed.

The corrected offline Alpine resolver rebuilt `bin/omamobile initramfs
--release` byte-for-byte to the preserved artifact: SHA-256
`3c0741b4ff8d41039663c9d4cf14a755ed44504ed08953c7c1e67e7ecd6b5870`, size
6,620,009 bytes, and staged-tree digest
`3c46c5b1930928b25c078520bba1a8b0d34b270debe7b064565ffcd4507002b0`.
All 576 entries including the root match, with no builder SSH keys, no dropbear
host keys, the exact `boot_b userdata` allowlist and the source `init`.

A second completely fresh pinned-toolchain chain build in another output
directory also passed. Its image and the preserved first fresh image are
byte-identical at
`4c914bee386e87e98bc3fcdc31038af7393c68ef84df437153fcf91be3439911`.
The first used one job and the second used two, so this also covers parallel
build scheduling. The separate `bin/omamobile` staging image remains
`22ad52a678…`; none is stock-backed or an installation candidate.

A subsequently attached fastboot device was enumerated as the only fastboot
target and queried by its pinned serial. It reported `product: kona` and
`Device unlocked: true`, but this fastboot implementation exposed no model,
current-slot, partition-size or version-bootloader values. `oem device-info`
was read-only and confirmed unlocked. With the user's explicit reboot approval,
it was rebooted without any image or partition write to identify the unmodified
installation and obtain stock evidence. It did not expose USB ADB within three
minutes and did not later reappear over ADB, fastboot or wireless target
discovery. Its current boot state is therefore unknown; independent OnePlus 8T
model identity, stock build provenance and `LIVE_DTB` were not obtained. No
flash, wipe, slot switch or partition write occurred.

The owner has since confirmed that `kona` is a valid OnePlus 8T identifier, so
`product: kona` plus that explicit confirmation is accepted for the pinned
fastboot candidate; a separate model string is not required. A ten-minute
serial-pinned read-only wait then found no device. The exact next requirement is
for that accepted candidate to reappear in stock-Android/ADB or fastboot so stock
build and live-DT evidence can be captured and the real qcom image built and
inspected. No Omarchy or NPU hardware result is claimed. Evidence
is in `out/kebab/review/device-20261124/report.json`; serials and network
identifiers remain confined to ignored private files.

## 20. Stock recovery artifacts and factory-restore boundary (2026-11-25)

The owner confirmed that `product: kona` plus the pinned serial is valid OnePlus
8T identity. This fastboot implementation exposes no current slot or partition
sizes, reports boot partition size zero, and has `critical unlocked: false`.
`fastboot fetch` is unsupported. The reference `boot-known-good.img` remains
byte-identical to `boot-m26-full.img` at
`4bb4e0aca3e5e607c6a0f60713e904725812222cd3d433463365fea1862c4036`, but its
DTB has a zero runtime-memory placeholder, so it cannot supply `LIVE_DTB`.

An official complete stock package was downloaded from OnePlus/ColorOS and
passed `unzip -t`:

| Evidence | Value |
| --- | --- |
| Package | `out/kebab/review/reference-recovery/stock/OnePlus8T_EEA_11.0.12.12.zip` |
| Build | European OxygenOS 11.0.12.12 |
| Fingerprint | `OnePlus/OnePlus8T_EEA/OnePlus8T:11/RP1A.201005.001/2112211330:user/release-keys` |
| Security patch | 2021-12-01 |
| Size | 2,976,553,132 bytes |
| SHA-256 | `5f0dc45fd5cd8303ce639905773e96a1e21fd0ef66adfa83aaa602f89098c3d2` |

`payload_dumper` 0.3.0 in an isolated virtual environment extracted the stock
images. Their SHA-256 values are: boot
`825f08618f06f4da7ddc2ff94dc9327aeb1cb0181406ddb158a5a8506dd97b96`, dtbo
`c34dbd3fe30650dab32ddb481e059a533fd53f84e46cba6da4f57a3d825d82a5`,
recovery `949fb40415fdec1e06afa45dd2d3ae39bdf397d5ccdc57b6824f90c30bcf8d8a`,
and vbmeta `1aa1a516a8ce32c2ea371bbba0e072923108eb75a4529b1d27b9e0589ad9db61`.
The stock package and extracted images are preserved, not installed.

The stock boot's exact kernel, ramdisk, DTB, offsets, OS patch level and command
line were repacked with only the kernel gzip-compressed. The resulting recovery
candidate is `stock/stock-recovery-boot.img`, 19,888,128 bytes, header v2, page
size 4096, SHA-256
`7c292e98fbc70c04c78eff3e819c021f9d819280cc310c3c2c58660ad045b043`.
The separate minimal memory-dump image is 3,649,536 bytes with kexec, Qualcomm
watchdog, simpledrm and its embedded init verified, SHA-256
`10f5217d4b6fa7efcbf602cfaaf99e49c9db78cf7609121e8d9dcbd5a46bda5d`.
All device transfer attempts failed before any partition write completed:

- large and reduced RAM boots froze or timed out;
- slot-specific and unsuffixed flash attempts rejected images or timed out;
- an independent small `vbmeta` write timed out;
- official fastboot 35.0.2 did not change the result;
- normal and `--disable-verification` stock-recovery flashes timed out;
- `flashing unlock_critical` received no device response within ten minutes.

No `dtbo`, `vbmeta`, ABL, radio, `devinfo`, calibration, boot or userdata write
completed. No stock Android boot, live FDT, NV backup or factory restore was
obtained. The private NPU manifest now records the official OTA build and
`stock_image_sha256` as downloaded provenance, explicitly not an installed or
booted stock image. `LIVE_DTB` is still absent.

The owner requests factory Android restoration and will re-unlock the
bootloader afterward. Do not relock before stock Android is verified. The next
step requires a responsive recovery channel and enabled critical flashing;
then restore verified stock, prove it boots, take recovery/NV backups, and
capture live DT/build evidence. If fastboot remains unable to complete a write,
a low-level stock recovery method is required rather than more image variants.
Full artifact paths and failure evidence are in
`out/kebab/review/reference-recovery/report.json`.
