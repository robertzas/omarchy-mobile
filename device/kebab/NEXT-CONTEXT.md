<!-- SPDX-License-Identifier: MIT -->
# OnePlus 8T port: next-context handoff (2026-11-22)

Read this before changing anything. The port has reached the offline/device
boundary. Do not redo the driver implementation or mistake host evidence for a
working phone NPU.

## Repositories and recorded build

- Main port: `/home/robertzas/projects/omarchy-oneplus8t`, PR target
  `origin/main`.
- Kernel source: `/home/robertzas/omamobile-kernel/wt-kebab-npu`, branch
  `omamobile-kebab-npu`, based on `origin/omamobile`.
- Kernel build output: `/home/robertzas/omamobile-kernel/out-kebab-npu`.
- Recorded reproducible build: `7.3.0-rc6-omamobile-push1-g8d50231ca275`.
  Later commits record the build or move userspace tests; they do not change
  driver code. `Image.gz` SHA-256:
  `70a68cbbd77b6065edd9b01fc7642f55077f4f650db92b1529beb37a0068868b`.
- Private ignored artifacts: `out/npu/` in the main repository. These include
  QAIRT/model manifests, firmware, chroot and modules; never commit them.
- Audited reference: `/home/robertzas/projects/postmarketos`, commit
  `a22cf8ecf228dae34ba6961c0eab026e03c4027c`.
- `kernel/arch/` contains untracked reference DTS copies which intentionally do
  not belong in the main PR. The maintained DTS is in the kernel worktree.

## Completed

- N0 exact OnePlus/msm_npu/SM8250 provenance and GPL/UAPI texts are locked in
  `device/kebab/npu/provenance.json`. Unresolved reference power/PAS probes were
  excluded, not imported under an assumed licence.
- Minimal first-light DTS/config, chainload fixtures and base/attended static
  DTs are implemented. No runtime overlays are used.
- Clean power, bounded PAS and static-DT attach modules build with pinned clang
  22.0.2. The native probe is packaged in the main port.
- Power holds both core/DSP resets. PAS checks power, hardware version and idle
  state before any write, builds the exact 18,792-byte six-queue HFI table,
  verifies reset release after PAS authentication and polls main/log readiness.
- Synchronous probes and real `phase_result` paths prevent `insmod` from
  producing false READY markers. Terminal errors remain bound and fatal.
- Independent final source review found no remaining HFI/READY correctness
  blocker. This is not hardware evidence.
- Offline QAIRT 2.52 CPU conv1x1 output is exact. The full two-head model was
  rebuilt with 16 unique calibration tensors, 30 disjoint held-out tensors and
  native uint8 output/quantization metadata. A 32-file AArch64 chroot has a
  complete `readelf` dependency closure.
- `tools/kebab-npu` validates offline fixtures and enforces identity-pinned,
  explicitly approved attended phases. The CPU detector remains the default.

## Validation already passed

- `tests/all`, including `packages/omamobile-device-kebab/test/all`.
- `tools/pr-check origin/main`.
- 6 chainload, 7 kernel, 16 NPU/fake-device, 51 ELF and 64 HFI fixtures.
- Kernel PR policy, checkpatch errors, W=1 builds of all 10 touched kernel C
  files, all 349 device trees with no new warnings, and all four binding checks.
- The only remaining kernel PR check failure is the required human
  `Signed-off-by`. Do not add an AI sign-off. Nothing has been pushed.

Useful read-only checks:

```sh
tools/pr-check origin/main
tools/kebab-npu --manifest out/npu/model-fixtures.json fixtures
python3 -I tests/kebab-npu.py

env KEBAB_KERNEL_DIR=$HOME/omamobile-kernel/wt-kebab-npu \
    KEBAB_KERNEL_OUT=$HOME/omamobile-kernel/out-kebab-npu \
    KEBAB_NPU_REQUIRE_NODE=1 KEBAB_NPU_ATTENDED_DTB=1 \
    python3 -I tests/kebab-kernel.py

env KEBAB_KERNEL_DIR=$HOME/omamobile-kernel/wt-kebab-npu \
    device/kebab/npu/tests/run-host-tests.sh
```

## Hard boundary / missing evidence

- Exact stock firmware build and source-image SHA-256 are still unknown.
  `out/npu/firmware/manifest.json` deliberately leaves them null and the tool
  refuses check/staging. Do not infer or invent them.
- An approved stock `LIVE_DTB` is unavailable, so the final qcom-abl boot image
  has not been built. The kernel/Image/DTB builds themselves pass.
- No new HTA context exists. The x86 QAIRT SDK has no HTA backend, and CPU
  contexts are not substitutes. Real HTA context generation requires hardware.
- N5-N15 have not run. No device command, staging write, module load, SCM call,
  register write, reboot or flash has occurred.
- Real watchdog/recovery, SSH, module, firmware, numerical HTA, application,
  performance and battery acceptance are unverified.

## Next offline work only

1. Read `AGENTS.md`, `CONTRIBUTING.md` sections 3 and 5,
   `device/kebab/NPU-PLAN.md`, `BRINGUP-M1.md`, `NOTES.md` and this handoff.
2. Re-run the read-only checks above before editing. Preserve existing work.
3. If owner stock source evidence exists offline, establish its exact build and
   image hash and complete the private firmware provenance. Do not guess it.
4. Finish any remaining host-only reproducibility or application-acceptance
   harnesses without fabricating HTA, accuracy, timing or power results. Keep
   the 300-unique-scene and separate held-out requirements intact.
5. If an approved `LIVE_DTB` becomes available, build and inspect the final boot
   image offline, but do not flash or boot it without fresh human approval.
6. Stop when the next step requires a device. Report the exact remaining
   evidence/gate instead of creating placeholder success results.

## Continuation objective

Continue the port offline from the committed state. Preserve the reviewed
power/PAS/HFI/attach implementation and CPU default. Validate the current state,
complete any remaining host-only provenance/reproducibility/application
harnesses, and stop before N5 or any device-affecting operation. Do not contact
the phone without a fresh explicit user instruction naming that operation.
