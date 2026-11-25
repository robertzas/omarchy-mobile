<!-- SPDX-License-Identifier: MIT -->
# OnePlus 8T port: next-context handoff (2026-11-24)

Read this before changing anything. The port has reached the offline/device
boundary. Do not redo the driver implementation or mistake host evidence for a
working phone NPU.

## Current handoff: 2026-11-25 02:40 UTC

- Main branch `oneplus8t` contains the 37-file integration at `887c4c05` and
  later documentation commits through `61c06f18`; this handoff is committed on
  top of those. Use `git log -1` for the exact new HEAD. Nothing was pushed.
  Tracked source is clean except pre-existing untracked `kernel/arch/`
  references, which are not part of the port. A fresh full source archive is
  `out/kebab/review/source-20261125.tar.zst`.
- Verified offline artifacts remain intact: rootfs
  `out/kebab/omamobile-rootfs-kebab-2026.11.24-aarch64.img.zst` SHA-256
  `85c62586149ffb5d60d201784ec573b1092e412cd0508a458544e1070c683bad`;
  release initramfs `3c0741b4…`; two fresh chain images `4c914bee…` are
  byte-identical; 1,087/1,087 repository package signatures verify; complete
  `tests/all` and `tools/pr-check origin/main` passed, including from an
  isolated committed checkout.
- The owner confirmed that fastboot `product: kona` plus the pinned serial is
  valid OnePlus 8T identity. Do not use the separate Pixel 7 Pro USB gadget or
  wireless `ceres-aw` device. The fastboot candidate has unstable sessions,
  reports no current-slot/partition sizes, reports boot partition size zero,
  and has `critical unlocked: false`. `fastboot fetch` is unsupported.
- A complete official stock OTA was downloaded and integrity-checked:
  `out/kebab/review/reference-recovery/stock/OnePlus8T_EEA_11.0.12.12.zip`,
  2,976,553,132 bytes, SHA-256
  `5f0dc45fd5cd8303ce639905773e96a1e21fd0ef66adfa83aaa602f89098c3d2`.
  It is European OxygenOS 11.0.12.12, build
  `OnePlus/OnePlus8T_EEA/OnePlus8T:11/RP1A.201005.001/2112211330:user/release-keys`,
  security patch 2021-12-01. The extracted stock boot, `dtbo`, `recovery` and
  `vbmeta` images are preserved under `stock/extracted/` with hashes in
  `out/kebab/review/reference-recovery/report.json`.
- A reduced stock recovery boot is ready at
  `out/kebab/review/reference-recovery/stock/stock-recovery-boot.img`, SHA-256
  `7c292e98fbc70c04c78eff3e819c021f9d819280cc310c3c2c58660ad045b043`,
  19,888,128 bytes, header v2, page size 4096. It preserves the exact stock
  ramdisk, DTB, offsets and command line; only kernel compression changed.
  A separate 3.65 MB memory-dump diagnostic is
  `out/kebab/review/reference-recovery/minimal-memory-dump-boot.img`, SHA-256
  `10f5217d4b6fa7efcbf602cfaaf99e49c9db78cf7609121e8d9dcbd5a46bda5d`.
- **No factory restore or partition write succeeded.** Large and small RAM
  boots froze, slot flashes rejected even small images, unsuffixed boot and
  independent `vbmeta` writes timed out, official fastboot 35.0.2 did not help,
  normal and `--disable-verification` stock-recovery flashes timed out, and
  `flashing unlock_critical` received no device response within ten minutes.
  `dtbo`, `vbmeta`, ABL, radio, `devinfo`, calibration and userdata writes were
  not completed. The reference backup is empty and no rooted live FDT was
  found. The stock DTB inside the working reference boot has a zero runtime
  memory-size placeholder and is not `LIVE_DTB`.
- The owner now wants **factory Android restored and will re-unlock the
  bootloader afterward**. Do not relock before stock Android is verified.
  The exact next requirement is a responsive recovery channel and enabled
  critical flashing. Only then apply verified stock recovery, reboot, prove
  stock Android works, take recovery/NV backups, and capture live DT/build
  evidence. If fastboot remains unable to complete a write, a low-level stock
  recovery method is required; more image variants will not fix it.
- N5-N15, HTA, application acceptance and Omarchy/NPU hardware operation remain
  entirely unverified. Do not claim them from host tests, stock downloads, or
  fastboot access. Detailed current evidence is in NPU-PLAN §20 and
  `out/kebab/review/reference-recovery/report.json`.

## Repositories and recorded build

- Main port: `$HOME/projects/omarchy-oneplus8t`, PR target
  `origin/main`.
- Kernel source: `$HOME/omamobile-kernel/wt-kebab-npu`, branch
  `omamobile-kebab-npu`, based on `origin/omamobile`.
- Kernel build output: `$HOME/omamobile-kernel/out-kebab-npu`.
- Recorded reproducible build: `7.3.0-rc6-omamobile-push1-g8d50231ca275`.
  Later commits record the build or move userspace tests; they do not change
  driver code. `Image.gz` SHA-256:
  `70a68cbbd77b6065edd9b01fc7642f55077f4f650db92b1529beb37a0068868b`.
- Private ignored artifacts: `out/npu/` in the main repository. These include
  QAIRT/model manifests, firmware, chroot and modules; never commit them.
- Audited reference: `$HOME/projects/postmarketos`, commit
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
- Two fresh x86 QAIRT CPU rebuilds match both models' libraries, CPU contexts
  and native outputs byte-for-byte. The real chroot passes repeatable ELF
  closure checks. Exact commands and hashes are in NPU-PLAN §13. This is CPU,
  not HTA, evidence.
- Offline scene/application schemas now enforce 300 unique original scenes,
  disjoint calibration sources, native metadata, per-class precision/recall,
  mAP50/mAP50-95 and real application/timing/energy/integration gates. The
  production loader rejects synthetic evidence and requires canonical
  owner-approved raw evidence bound to stack, calibration and normalized
  predictions. Benchmark remains blocked without a real structured producer
  and raw N12 evidence. No real application result or adoption pass exists.
- The complete ONNX-to-CPU pipeline reproduces twice offline with CPython
  3.12.15. AArch64 code/data matches accepted libraries under `LC_ALL=C`; only
  the historical build ID remains unrecovered. Base modules (1,812), a
  byte-reproducible release initramfs and the AArch64 device package are built.
  Exact artifact hashes and commands are in NPU-PLAN §14.
- Synthetic header-v4 chain images reproduce byte-for-byte and carry complete
  `images/TOOLCHAIN` provenance. The guarded qcom repository installer and its
  fake-fastboot tests are complete; qcom bundles are refused. Shell kebab board
  identity, scale 3 and cheetah-only fingerprint fallback are tested. See
  NPU-PLAN §15 and the 2026-11-24 NOTES entry.
- A verified offline rootfs now exists. The corrected public-key audit accepts
  all 1,087 remaining archives; seven archives requiring the still-absent
  Omarchy Mobile signer are preserved in quarantine, not used or re-signed.
  The current shell and committed compatibility packages were built from local
  source with the existing contributor key. The rootfs passes its full smoke
  test, independent SHA-256 and compressed-stream checks. Exact provenance and
  artifact hashes are in NPU-PLAN §16 and the later 2026-11-24 NOTES entry.
- The verified rootfs passed the qcom installer's fake-fastboot dry-run and a
  retained full fake-run payload inspection. Only `getvar` was read; the plan
  was exactly `boot_b` and raw `userdata`; the phone remains in fastboot with no
  slot switch or reboot until an attended, verified ABL slot-B boot procedure
  exists. The real OnePlus 8T is not
  attached: the only USB gadget identifies itself as Pixel 7 Pro (M1), so it
  was not queried or modified. Two bounded build-ID probes found no exact
  historical match and did not replace accepted artifacts. See NPU-PLAN §17.
- Independent-review fixes are validated: qcom no longer reboots into an
  unselected slot; Alpine constraints implement apk semantics and match its
  289-pair oracle matrix; host-chain builds pin and record the actual clang,
  linker and mkbootimg/script/interpreter. The fresh chain and staged
  `bin/omamobile images` runs pass, and all new source paths are account-free.
  See NPU-PLAN §18 and `out/kebab/review/chain-provenance/`.
- Commit `887c4c05` also passed `tests/all` from an isolated committed tree
  without `out/` or `kernel/arch/`. The corrected resolver reproduced the
  release initramfs bytes and staged tree exactly. A second completely fresh
  chain build is byte-identical to the first at `4c914bee…`. A later `kona`
  fastboot candidate exposed no model and did not re-enumerate after an approved
  identification reboot; no stock evidence or independent OnePlus identity was
  obtained and no write occurred. See NPU-PLAN §19.

## Validation already passed

- `tests/all`, including `packages/omamobile-device-kebab/test/all`.
- `tools/pr-check origin/main`.
- 10 chainload, 7 kernel, 8 Alpine offline, 21 core NPU/fake-device,
  15 reproduction, 18 acceptance, 51 ELF and 64 HFI fixtures.
- Kernel PR policy, checkpatch errors, W=1 builds of all 10 touched kernel C
  files, all 349 device trees with no new warnings, and all four binding checks.
- The only remaining kernel PR check failure is the required human
  `Signed-off-by`. Do not add an AI sign-off. Nothing has been pushed.
- The rootfs build's `tests/rootfs-smoke`, 150 current-shell checks, 244
  committed omamobile-omarchy checks and 13 committed firstboot checks passed.
  All 1,087 repository package signatures verify with the existing trusted
  public keys and the kebab contributor key. The real-rootfs fake-fastboot
  dry-run, retained personalized-image `e2fsck`/`debugfs` checks, and the full
  standalone installer regression suite also passed.

Useful read-only checks:

```sh
tools/pr-check origin/main
tools/kebab-npu --manifest out/npu/model-fixtures.json fixtures
python3 -I tests/kebab-npu.py
python3 -I tests/alpine-offline.py
python3 -I tests/kebab-reproduce.py
python3 -I tests/kebab-acceptance.py
tools/kebab-npu fixtures elf-closure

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
  has not been built. The kernel/Image/DTB builds themselves pass. A later
  fastboot candidate reported `kona` and unlocked but no model, current slot or
  partition sizes. It was rebooted with approval for identification and did not
  re-enumerate over ADB or fastboot; its boot state is unknown. The owner has
  confirmed `kona` as a valid OnePlus 8T identifier, so fastboot identity is
  accepted, but the candidate is currently absent and stock evidence is missing.
  No flash, wipe or partition write occurred. The separate Pixel 7 Pro gadget
  and wireless `ceres-aw` device are
  non-target and were not modified.
- AArch64 code/data reproduces under `LC_ALL=C`; only the original 20-byte GNU
  build ID is unrecovered. Accepted artifacts are unchanged and no build ID was
  patched. Full-model `model.cpp` differs only in original calibration-path
  command metadata; `exact_converter_outputs` remains false.
- A verified rootfs now exists (NPU-PLAN §16). The earlier 95-of-1,094 audit
  omitted the already pinned Arch Linux ARM signer. Seven packages requiring
  the still-absent Omarchy Mobile signer `92673F1ED54C9977` are quarantined;
  the final 1,087-of-1,087 audit uses only existing trusted public keys and
  the kebab contributor key. No unknown key was imported and no existing
  package was re-signed. The direct qcom repository installer is implemented;
  qcom bundles are refused.
- No real 300-scene corpus, HTA predictions, application timing, energy or
  integration results exist. The 30 numerical held-out tensors are not scenes.
- No new HTA context exists. The x86 QAIRT SDK has no HTA backend, and CPU
  contexts are not substitutes. Real HTA context generation requires hardware.
- N5-N15 have not run. Host device enumeration found no correct target; no
  OnePlus 8T command, staging write, module load, SCM call, register write,
  reboot or flash has occurred.
- Real watchdog/recovery, SSH, module, firmware, numerical HTA, application,
  performance and battery acceptance are unverified.

## Next offline work only

1. Read `AGENTS.md`, `CONTRIBUTING.md` sections 3 and 5,
   `device/kebab/NPU-PLAN.md`, `BRINGUP-M1.md`, `NOTES.md` and this handoff.
2. Re-run the read-only checks above before editing. Preserve existing work.
3. If owner stock source evidence exists offline, establish its exact build and
   image hash and complete the private firmware provenance. Do not guess it.
4. The rootfs is complete and verified; preserve its manifest, signature audit
   and quarantined unverifiable packages. Do not import the still-absent
   Omarchy Mobile signer `92673F1ED54C9977` or re-sign those packages. A qcom
   release bundle/profile is still future work; only the direct repository
   installer is implemented.
5. Evaluate the application harness only with a real curated 300-scene corpus
   and supplied real results. Preserve the separate numerical held-out set and
   CPU default; never manufacture predictions, timing, energy or adoption.
6. If an approved `LIVE_DTB` becomes available, build and inspect the final boot
   image offline, but do not flash or boot it without fresh human approval.
7. Stop when the next step requires a device. Report the exact remaining
   evidence/gate instead of creating placeholder success results.

## Persisted restart state (2026-11-24)

### Working trees and local integration commit

- Main repository: `$HOME/projects/omarchy-oneplus8t`, branch
  `oneplus8t`. The integration described here and in NPU-PLAN §13-§19 is a
  local source commit on top of base `fca33018`; use the branch's current HEAD
  for its exact commit ID. Nothing has been pushed. The ignored 37-file source
  snapshot remains preserved separately, and the untracked `kernel/arch/`
  reference copies are not part of the commit.
- Kernel worktree: `$HOME/omamobile-kernel/wt-kebab-npu`, clean at
  `89f11512e` on `omamobile-kebab-npu`; output
  `$HOME/omamobile-kernel/out-kebab-npu`.
- Reference checkout: `$HOME/projects/postmarketos`, unchanged at
  `a22cf8ecf228dae34ba6961c0eab026e03c4027c`.
- Pre-existing untracked `kernel/arch/` reference DTS copies remain untouched.
  The reviewed kernel power/PAS/HFI/attach implementation is unchanged.
- Final 2026-11-24 validation: full `tests/all` and `tools/pr-check origin/main`
  pass, including the opt-in chain integration checks. No device was contacted.

### Durable artifacts

| Artifact | Path | SHA-256 |
| --- | --- | --- |
| Base modules, 1,812 modules | `$HOME/omamobile-kernel/out-kebab-npu/modules-7.3.0-rc6-omamobile-push1-g8d50231ca275.tar.zst` | `f4777fbea63f36ed861601b6d4efbd570d1c4ab6b38765aa856c542d0d87490c` |
| Release initramfs | `$HOME/omamobile-kernel/out-kebab-npu/initramfs.cpio.lz4` | `3c0741b4ff8d41039663c9d4cf14a755ed44504ed08953c7c1e67e7ecd6b5870` |
| Synthetic direct chain, run6/run8 | `$HOME/omamobile-kernel/out-kebab-npu/chain-integration/run{6,8}/images/boot-chain.img` | `45643bfa2ec0a82e5221e9c390336ab8b4652a0eed0cb177aeb47f5988e83bfd` |
| `bin/omamobile images` chain and provenance | `$HOME/omamobile-kernel/out-kebab-npu/images/boot.img`, `TOOLCHAIN` | `b1ae336bad3ca1e8c45ea7f999aa1e533b532286b38582b3a9c2b7dedfea197b` |
| Review-fix synthetic chain and actual provenance | `out/kebab/review/chain-provenance/kernel-out/images/boot.img`, `TOOLCHAIN` | `22ad52a67862f648ecc94476401fcf90f16e2823b6d7205a5f0c465e8800b6ea` |
| Contributor-signed device package | `out/kebab/repo/aarch64/omamobile-device-kebab-0.1.0-1-aarch64.pkg.tar.zst` | `67a70d3fc2eccf90790af6d5292d5f8c9b7b480055f21b1b7216c47cddb91bd0` |
| Verified offline rootfs | `out/kebab/omamobile-rootfs-kebab-2026.11.24-aarch64.img.zst` | `85c62586149ffb5d60d201784ec573b1092e412cd0508a458544e1070c683bad` |
| Real-rootfs fake installer evidence | `out/kebab/review/installer-20261124/report.json` | retained fake-installed image `41688ea2a64ff6ed66a7fa321ace9461419f83991423dbba89782e85133729ea` |
| Complete offline model pipeline report | `out/npu/reproduction-full-offline-20261123-v5/report.json` | manifest `a62a81c2cb99cc2c593c21a883ebdec16d917bf0c474e8eceb82ca8f575254a5` |
| Package signature audit | `out/kebab/review/signature-audit.json` | 1,087 of 1,087 accepted; seven unverifiable packages quarantined |
| Complete modified/new source archive (37 files, regenerated after this handoff) | `out/kebab/review/worktree-changes.tar.zst` | current working-tree snapshot |

The direct synthetic chain outputs are reproducible; they are not installation
inputs. The `bin/omamobile images` output is also reproducible but uses a
different stage-2 development `Image`, so its hash is not conflated with the
direct chain hash. The rootfs above is host-built and smoke-tested, not an
installation result. No final qcom-abl boot image, release bundle or
hardware-validated NPU artifact exists.

### Exact remaining work and blockers

1. **Rootfs complete:** the corrected audit and source-built compatibility
   packages closed this gate offline. The verified image and its manifest are
   listed above. Seven archives still require Omarchy Mobile signer
   `92673F1ED54C9977` (primary
   `5260322A6183EC4052BB5F0992673F1ED54C9977`) and remain quarantined, never
   installation inputs. Do not import that key or re-sign those archives.
2. **Stock boot provenance:** obtain the approved stock `LIVE_DTB` and exact
   stock build/source-image SHA-256. Do not infer either. Only then build the
   final qcom-abl image offline and inspect it; do not flash without fresh
   human approval.
3. **Real installation:** the verified rootfs exists and passed the direct
   qcom repository installer's fake-fastboot dry-run and retained payload
   inspection (`tools/install-phone`, `kona`, only `boot_b` and raw `userdata`).
   A real dry-run still needs the final non-synthetic boot image and a uniquely
   identified OnePlus 8T. The owner confirmed `kona` as valid target identity;
   the candidate's post-reboot state is unknown and it is not currently
   discoverable. Qcom release
   bundles/provisioning profiles are not implemented and remain refused.
4. **NPU:** obtain real stock firmware evidence, generate HTA contexts and run
   N5-N15 on the attended OnePlus 8T. CPU reproduction and application schemas
   do not prove HTA execution. The CPU detector remains default.
5. **Historical build IDs:** optional only. The original pre-strip build
   directory/SDK include path is unrecorded; do not patch a build ID. Accepted
   code/data already matches under `LC_ALL=C`.
6. **Committing:** the reviewed 37-file integration and subsequent validation
   documentation are committed locally on top of base `fca33018`, with no push
   and no AI `Signed-off-by`. Preserve
   the separate source snapshot, ignored artifacts and untracked `kernel/arch/`
   references. Any later change needs its own review and authorization.

### New-context checks

Use the built `dtc` and existing kernel fixtures, plus the persisted prebuilt
chain outputs, to avoid unnecessary rebuilds:

```sh
PATH="$HOME/omamobile-kernel/out-kebab-npu/scripts/dtc:$PATH" \
KEBAB_KERNEL_DIR="$HOME/omamobile-kernel/wt-kebab-npu" \
KEBAB_KERNEL_OUT="$HOME/omamobile-kernel/out-kebab-npu" \
KEBAB_NPU_REQUIRE_NODE=1 KEBAB_NPU_ATTENDED_DTB=1 \
KEBAB_CHAIN_INTEGRATION=1 \
KEBAB_STAGE1_ROOT=$HOME/omamobile-kernel/out/chain/chain/x \
KEBAB_STAGE1_ROOT_SHA256=5a4eed54ab7cf439b6a16bfa1df0e4656c2c075ab92597e3f0edf2624aaf4ba7 \
KEBAB_CHAIN_PREBUILT1="$HOME/omamobile-kernel/out-kebab-npu/chain-integration/run6" \
KEBAB_CHAIN_PREBUILT2="$HOME/omamobile-kernel/out-kebab-npu/chain-integration/run8" \
KEBAB_CHAIN_PROVENANCE_PREBUILT="$PWD/out/kebab/review/chain-provenance/build" \
KEBAB_CHAIN_MKBOUTIMG_PY="$PWD/out/kebab/review/chain-provenance/aosp/system/tools/mkbootimg/mkbootimg.py" \
tests/all

tools/pr-check origin/main
```

Before any hardware operation, re-enumerate attached devices, pin every command
by serial, and require two independent OnePlus 8T identifiers. Never use the
non-target Pixel 7 Pro gadget. Keep SCM/MMIO, module, staging, flash and reboot
work inside the approved, reviewed gate and stop immediately if identity is
ambiguous. Never claim HTA or application acceptance without real evidence.

## Continuation objective

Continue the port offline from the committed state. Preserve the reviewed
power/PAS/HFI/attach implementation and CPU default. Validate the current state,
complete any remaining host-only provenance/reproducibility/application
harnesses, and stop before N5 or any device-affecting operation. Do not contact
the phone without a fresh explicit user instruction naming that operation.
