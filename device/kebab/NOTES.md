# SPDX-License-Identifier: MIT
# Omarchy Mobile on the OnePlus 8T (kebab, SM8250): notes

This file records what is known about this device for the Omarchy Mobile port.
Working reference for kebab (SM8250) drivers, DT and boot flow:
postmarketOS `linux-postmarketos-qcom-sm8250` plus the OnePlus 8T device
support (a working Linux on this hardware), and mainline
`sm8250-oneplus-kebab.dts` (local checkout, kept outside git).

## 2026-11-25: stock recovery downloaded, factory restore still blocked

- Official European OxygenOS 11.0.12.12 OTA is preserved at
  `out/kebab/review/reference-recovery/stock/OnePlus8T_EEA_11.0.12.12.zip`,
  2,976,553,132 bytes, SHA-256
  `5f0dc45fd5cd8303ce639905773e96a1e21fd0ef66adfa83aaa602f89098c3d2`.
  Its exact build is `OnePlus/OnePlus8T_EEA/OnePlus8T:11/RP1A.201005.001/2112211330:user/release-keys`,
  security patch 2021-12-01. The archive passed integrity checks; stock boot,
  `dtbo`, `recovery` and `vbmeta` were extracted and hashed locally.
- A reduced stock recovery boot preserves the exact stock payload with only
  kernel compression changed: `stock/stock-recovery-boot.img`, 19,888,128
  bytes, header v2, page 4096, SHA-256
  `7c292e98fbc70c04c78eff3e819c021f9d819280cc310c3c2c58660ad045b043`.
  A separate minimal memory-dump image is `10f5217d…`. Full paths and extracted
  hashes are in `out/kebab/review/reference-recovery/report.json`.
- No factory restore or partition write succeeded. RAM boots froze, slot and
  unsuffixed flashes rejected or timed out, independent `vbmeta` writes timed
  out, fastboot 35 did not help, normal and `--disable-verification` stock
  flashes timed out, and `flashing unlock_critical` got no response in ten
  minutes. The reference backup is empty; the working reference DTB has zero
  runtime memory size, so it is not `LIVE_DTB`.
- The owner wants factory Android restored and will re-unlock afterward. Do
  not relock before stock Android is verified. A responsive recovery channel
  and enabled critical flashing are required next; otherwise a low-level stock
  recovery method is needed. No Omarchy/NPU hardware success is claimed.

## 2026-11-24 (committed-state reproduction and fastboot identification attempt)

- Commit `887c4c05` passed the complete `tests/all` suite from an isolated copy
  with no `out/` or `kernel/arch/`; only `git ls-files` metadata was required by
  `tests/stage-boot-files`. The corrected Alpine resolver reproduced the release
  initramfs and staged tree exactly (`3c0741b4…`, tree `3c46c5b1…`), all 576
  entries with no keys and the exact UFS allowlist. Two completely fresh pinned
  chain outputs are byte-identical at `4c914bee…`, across one- and two-job
  builds. No accepted artifact was replaced.
- A later single fastboot device reported `product: kona` and unlocked=true but
  exposed no model, current slot or partition sizes. It was rebooted with the
  user's approval to identify the unmodified installation, then did not appear
  over USB ADB, fastboot or wireless target discovery. Its boot state is unknown;
  independent OnePlus 8T identity and stock `LIVE_DTB` were not obtained. No
  flash, wipe, slot switch or partition write occurred. The next step requires
  that candidate to reappear in an identifiable stock-Android/ADB or fastboot
  state. Private serial/network evidence stays out of the repository.
- The owner subsequently confirmed that `kona` is a valid OnePlus 8T identifier.
  `product: kona` plus that explicit confirmation is now accepted for the pinned
  fastboot candidate; a separate model string is not required. A ten-minute
  serial-pinned read-only wait found no device, so stock build/LIVE_DTB capture
  and every write remain blocked on the candidate reappearing.

## 2026-11-24 (final offline pass): real-rootfs installer evidence and target boundary

- The verified rootfs passed the qcom repository installer's fake-fastboot
  dry-run: only `devices` and `getvar all` were called; the plan was exactly
  `boot_b` and raw `userdata`; no slot switch or reboot is issued. A retained
  full fake run passed ext4 and
  read-only payload inspection: firstboot personalization, root key, exact
  descriptor, kebab shell identity/fingerprint/scale and no boot updater. Logs
  and the retained-image hash are in `out/kebab/review/installer-20261124/`.
  Its boot input was explicitly non-installable, not the synthetic chain.
- No OnePlus 8T is available over USB ADB, fastboot or wireless ADB. The only
  USB gadget identifies itself as **Pixel 7 Pro (M1)**; a wireless ADB candidate
  reported `ceres-aw`/`ceres`/`JT215M-H01`. Both are non-target: the USB gadget
  was not queried, and the wireless candidate was disconnected after read-only
  identification. Neither was modified. No OnePlus 8T identity, stock
  `LIVE_DTB` or exact stock build/source-image hash
  can be established from it. Any later device operation must re-enumerate and
  independently verify the correct phone by serial-pinned commands.
- Two bounded namespace probes tested build-ID provenance without modifying
  accepted artifacts. The C-locale candidates still match every accepted byte
  except the 20-byte build-ID note, but neither the parent `qnn-model` path nor
  the historically matched `lib-yf224-q8` path reproduces an accepted build ID.
  The optional pre-strip path/SDK provenance remains unresolved; no arbitrary
  search or artifact replacement followed. See `out/npu/probe/build-id/report.json`.
- Independent review fixes are validated: qcom now writes only `boot_b` and raw
  `userdata`, then stays in fastboot with no slot switch/reboot or false boot
  claim; Alpine constraints match apk-tools on 289/289 comparison pairs and all
  eight offline tests; a fresh pinned-clang chain build and incremental rebuild
  pass, and `bin/omamobile` records the actual tree mkbootimg, interpreter and
  pinned stage-1 tools. The final synthetic staging image is `22ad52a678…`, not
  a real installation image. No new source line contains an account path.

## 2026-11-24 (later): verified offline rootfs, boot and device gates unchanged

- The earlier signature audit had omitted the already pinned Arch Linux ARM
  Build System key `68B3537F39A313B3E574D06777193F152BDBE6A6`. A corrected
  `gpgv` audit verifies 992 Arch archives. Seven packages requiring the absent
  Omarchy Mobile signer `92673F1ED54C9977` are preserved in quarantine under
  `out/kebab/review/rootfs-20261124/`; none was used or re-signed. The final
  repository audit verifies all 1,087 remaining archives: 992 Arch Linux ARM,
  53 Omarchy, 38 Omarchy Mobile release-signed and four contributor-built.
- The current kebab shell was built from the working tree (150 checks,
  `aecfc58d…`). `omamobile-omarchy` 0.1.49 was built from local Git commit
  `62b1c5aa` (244 checks, `fcafa9c4…`), and firstboot 0.1.4 from `41ad322c`
  (13 checks, `2284e35d…`). All 30 Omarchy 4.5 patches applied. The QML test
  distinguishes a pristine upstream `qmlformat` failure from a new regression;
  no runtime patch or updater check was bypassed.
- `out/kebab/omamobile-rootfs-kebab-2026.11.24-aarch64.img.zst` is a verified
  offline rootfs: 6,753,368,897 bytes, SHA-256
  `85c62586149ffb5d60d201784ec573b1092e412cd0508a458544e1070c683bad`.
  Its full smoke test, independent checksum and compressed-stream check pass.
  No missing package, per-machine state or untrusted archive is present.
- No approved stock `LIVE_DTB` or exact stock build/source-image hash exists,
  so no final qcom-abl image was built. The synthetic chain was not used as an
  installation input, and no real installer dry-run or phone access occurred.
  Real application evidence, new HTA contexts and all N5-N15 gates remain open.

## 2026-11-24: reproducible synthetic chain, qcom installer and release trust boundary

- Two direct synthetic chain builds are byte-identical (`45643bfa…`), and
  repeated `bin/omamobile images` builds are byte-identical (`b1ae336b…`).
  Header v4, zero external ramdisk, disabled UFS, full embedded payload and
  `images/TOOLCHAIN` are verified. Offline container pulls are blocked, and
  stage-1 ikconfig/VDSO build IDs no longer change the image. Nine chainload
  tests pass. The synthetic DTB is not an installation input.
- `tools/install-phone` now implements the guarded qcom path: `kona` identity,
  only `boot_b` and raw `userdata`, no set-active, sparse conversion,
  `AUTO_WRITE=yes` or Google provisioning. Full fake-fastboot dry-run/write
  tests pass. Bundle tools reject qcom-abl, including unquoted descriptors.
- The device package carries its descriptor and passes compile/payload tests;
  its contributor-signed hash is
  `67a70d3fc2eccf90790af6d5292d5f8c9b7b480055f21b1b7216c47cddb91bd0`.
  Shell board identity, scale 3 and cheetah-only fingerprint geometry pass
  their tests (OWL under Bun).
- Offline rootfs setup works, but no rootfs was produced. One corrupt
  `mise-bin-2026.11.7` archive was excluded. Required signing subkey
  `77193F152BDBE6A6` and Omarchy Mobile signer `92673F1ED54C9977` are absent
  from the available trusted public keyrings; only 95 of 1,094 archives passed
  the signature audit. No unknown key was imported and no package was resigned.
  Owner-approved updated public-key evidence is required before another rootfs
  attempt.
- The complete host suite and `tools/pr-check origin/main` pass. No phone was
  contacted. `LIVE_DTB`, stock build/image provenance, real application
  evidence, new HTA contexts and all N5-N15 hardware gates remain open.

## 2026-11-23 (later): offline model, initramfs and package build closure

- The complete ONNX-to-CPU pipeline now runs twice offline with isolated
  CPython 3.12.15. Conv conversion is exact; full-model code and weights match,
  with only the original calibration-path command metadata different. See
  NPU-PLAN §14 and `reproduction-full-offline-20261123-v5/report.json`.
- AArch64 code/data matches accepted libraries under `LC_ALL=C`; complete
  section comparison leaves only the 20-byte GNU build ID. No build ID was
  patched and accepted artifacts were not replaced. Exact historical build-ID
  provenance is still open, but the code/data mismatch is solved.
- `OMAMOBILE_HOST_MODULES=1` built 1,812 base modules without Docker (17,126,280
  bytes, `f4777fbe…`). `ALPINE_OFFLINE=1` built the release initramfs twice
  byte-for-byte (6,620,009 bytes, `3c0741b4…`) with no SSH/host keys and exact
  storage allowlist. The offline resolver has four new tests and rejects the
  cached musl-dev/base version mismatch.
- The kebab device package now cross-builds cleanly as AArch64 (18,765 bytes,
  `84fb37c5…`). Its local repository index is unsigned and not a release repo.
- No approved stock `LIVE_DTB`, signed rootfs dependency closure or application
  corpus exists. No final boot image/rootfs/bundle was built, no phone was
  contacted, and N5-N15/new HTA contexts remain hardware-gated.

## 2026-11-23: offline CPU reproduction and application-acceptance harnesses

- Persisted main `fca33018`, kernel `89f11512e` and reference `a22cf8ec`
  matched. `tools/pr-check origin/main` and the full host suite passed during
  initial validation and again after all changes. The reviewed kernel
  power/PAS/HFI/attach implementation was not changed, no
  phone was contacted, and the CPU detector remains default.
- Added fail-closed host validation for exact HTA runtime bindings, finite
  numerical tolerances, all six firmware segments and their manifest, and native
  output sidecars. Benchmark is blocked pending a real structured producer and
  raw N12 evidence; fake logs cannot create a report. The focused suites now
  pass 21 core, 13 reproduction and 18 acceptance tests.
- `fixtures reproduce` rebuilt both x86 model libraries, both CPU contexts and
  all native CPU outputs twice with byte-identical hashes; see NPU-PLAN §13 for
  the complete table. QAIRT/NDK tree digests and the actual system clang 23.1.5
  are pinned in the ignored private manifest. This is explicitly `QnnCpu`, not
  HTA evidence. The merged base chroot and QAIRT records also pass interpreter
  and transitive ELF dependency closure for all 32 ELF files.
- Accepted AArch64 libraries do not reproduce: conv1x1 is `4b0c5baa…` rather
  than `b3fe73fb…`, full-model is `98a11909…` rather than `d87b31d0…`.
  Executable `.text` differs too. Failed outputs are preserved, accepted files
  are untouched, and no success report was written. ONNX conversion remains
  unexecuted because a pinned Python 3.12 environment is absent; hashed
  converter outputs are the explicit starting point.
- The new application harness requires 300 unique original scenes, disjoint
  calibration sources, annotations/native metadata, per-class precision/recall
  and mAP, real end-to-end >=2x speed, energy, integration, thermal and recovery
  evidence. Owner-approved raw evidence binds stack, model, calibration,
  normalized predictions and collection records; the host proves consistency,
  not physical authenticity. It rejects synthetic production evidence and keeps
  CPU on missing or failing evidence. No real corpus/results exist, so no
  application result or adoption pass was fabricated; the 30 tensors are unchanged.
- Stock build/image provenance and an approved stock `LIVE_DTB` are still
  absent. Firmware check still rejects staging, no qcom-abl image was built,
  and N5-N15/new HTA contexts remain hardware-gated.

## 2026-11-22: offline implementation reaches the device boundary

- All remaining source-level work through power, bounded PAS, HFI, reset
  release, readiness and attach preparation is implemented and independently
  reviewed. No source-level correctness blocker remains in the final focused
  review. No firmware or hardware functionality is claimed.
- Power holds both core/DSP resets; PAS checks power, hardware version and idle
  state before any write, builds the exact 18,792-byte six-queue HFI table,
  verifies both resets released after authentication, and polls main/log
  readiness. Synchronous probes and real `phase_result` paths prevent `insmod`
  from turning failures into READY markers. Fake phase failures are fatal.
- The recorded clean build is `7.3.0-rc6-omamobile-push1-g8d50231ca275`, with
  `Image.gz` SHA-256 `70a68cbbd77b6065edd9b01fc7642f55077f4f650db92b1529beb37a0068868b`.
  Final module hashes are power `a3b8cad6f9ae…`, PAS `3758eb38ba0a…`, attach
  `a7fc40f823bc…`. Base/attended DT hashes are `df39d4254b37…` and
  `9c0a0cad4bf9…`. Later commits only record artifacts or move userspace tests.
- Main `tools/pr-check` and full `tests/all` pass: 6 chainload, 7 kernel, 16
  NPU/fake-device, 51 ELF and 64 HFI fixtures. Kernel PR checks report policy
  pass, no checkpatch errors, W=1 builds of all 10 touched kernel C files, all
  349 device trees with no new warnings, and all four binding checks. The only
  remaining kernel PR failure is the required human Signed-off-by; no AI
  sign-off was added and nothing was pushed.
- Exact stock firmware build/image provenance and an approved stock `LIVE_DTB`
  are still missing. N5-N15 have not run. No device command, staging write,
  module load, SCM call, register write, reboot or flash occurred. The next
  progress requires that evidence or a connected, approved kebab.

## 2026-11-22: N0 locked, first-light/static-DT builds pass, no phone run

- N0 is closed only under a clean-import policy recorded in
  `npu/provenance.json`. The `msm_npu` baseline is OnePlus
  `cad09e061ef6cf689a4a1e54d27562e0f042236a`; all baseline/reference blob IDs
  and the reference delta are pinned. The SM8250 reference archive is pinned to
  commit `3c5440e9dd3c3e3b5735ad8f1b22bdfd02c707d9` and its recorded
  SHA-256/SHA-512 both verify. Exact GPL and UAPI-exception texts are included.
- The reference `npu-power` clock provenance is contradictory: its unidentified
  `85e7774d…` blob is not in ten official OnePlus branches, which all carry
  `7972284a…`. Reference `npu-power` and `npu-pas` are excluded, not imported
  under an assumed licence. Clean implementations are required.
- The only kernel worktree is `wt-kebab-npu`, based on `origin/omamobile` at
  `26867fc4e826a03d1095341af50b6165d4ea5164`. The main port and all host tools
  remain in this repository for an eventual clean PR to `origin/main`.
- The minimal first-light DT leaves every remote processor and unrelated block
  disabled. Static direct/PAS NPU nodes are also disabled and use the reviewed
  vendor SIDs `0x1081/0x1082/0x10A1/0x10A2/0x10C1/0x10C2` (mask `0x400`) and
  IRQs 364/366/368/365. The 5 MiB NPU reservation and all other stock reserved
  regions are preserved.
- The full kernel build passed with pinned clang 22.0.2:
  `7.3.0-rc6-omamobile-push1-g26867fc4e826-dirty`, `Image.gz` SHA-256
  `22765f616b956943480ea3aed390fbe082c800ed8f9b41b41199d748a860c5dd`.
  Static-NPU base DTB SHA-256:
  `65a094bc188177a685281d953af0624b2a6434e92796edb18e706c3ad173a55c`.
  `CHECK_DTBS=y W=1`, direct strict checkpatch, seven kernel fixtures, and six
  chainload fixtures pass. The two remaining DTC warnings are pre-existing
  disabled-DSI warnings. A final boot image still needs an approved stock
  `LIVE_DTB`; nothing has booted.
- `tools/kebab-npu` and `tools/lib/kebab_npu/` now implement fail-closed
  firmware/manifest checks, native float fixtures, identity-pinned staging and
  phases, actual native-output comparison, and post-N12 benchmarking. Fourteen
  offline/fake-device tests pass, including nonzero QNN failure propagation.
  QAIRT 2.52's own help confirms both native input and output options.
- N2 offline builds pass with one pinned clang 22.0.2 and zero compiler
  warnings: power `1021a72bcbcb…`, PAS `a93aed6c5cac…`, attach
  `281d01378fd8…`. The attach module has 23 exact file provenance records,
  including a static musl native probe, and
  no runtime DT mutation/autoload; PAS has 51/51 parser tests. A separate
  static attended DT enables only the three NPU nodes and is never an overlay.
  Clean power deliberately lacks HFI/GPR/TCM, so N9 remains blocked even if N6
  clocks later pass.
- N3 offline QAIRT work produced a real conv ONNX/model library/CPU context
  with exact native output and a full two-head model library using 16 unique
  calibration tensors and 30 disjoint held-out tensors. Actual QAIRT CPU
  execution exposed and fixed the NCHW-to-native-NHWC layout mismatch. The
  private 32-file AArch64 chroot has a complete `readelf` dependency closure.
  These are not HTA results.
- N3 remains open: the exact stock build ID/private stack manifest is missing,
  and the x86 QAIRT SDK has no HTA backend with which to generate a new HTA
  context offline. Existing private reference contexts are not newly generated
  or accepted. N5-N15 have not run. No device command, staging write, module
  load, register write, reboot, or flash occurred.
- Final `tests/all` passed with `packages/omamobile-device-kebab/test/all`
  included, real `dtc`, and all kernel/NPU fixtures enabled. The untracked-file
  identifier/binary scan found zero findings. Generated modules and the static
  probe are only in ignored output directories. The final static-only probe
  cleanup re-ran the 14 NPU and seven kernel fixtures successfully. No Git
  commit, stage, rebase, reset or push was made.

## 2026-11-20: offline plan split, NPU not yet a hardware result

- [BRINGUP-M1](BRINGUP-M1.md) is now an offline-first, attended runbook. It
  removes the earlier raw-fastboot examples and false "works" status. The
  current tools can build a qcom-abl chain image, but `flash`, `push`, and the
  automatic fastboot path refuse this boot method before phone I/O. A
  persistent install is blocked on a guarded kebab writer, the phone's actual
  UFS/ABL facts, verified stock recovery, and the slot-flag decision.
- `kona` is a SoC-family fastboot product, not sufficient device identity.
  Every hardware-affecting step requires a pinned serial and independent kebab
  evidence; Linux-side changes recheck `oneplus,kebab` on the same connection.
- [NPU-PLAN](NPU-PLAN.md) is the authoritative NPU track. The reserved
  `npu_mem` region and the CDSP/FastRPC nodes in the reference DTS do **not**
  prove HTA/NPU execution. A QNN backend message alone is not an acceptance
  test either: actual device execution, output correctness, sustained
  performance, thermal/power behaviour, and recovery all have separate gates.
- The read-only reference audit inspected commit
  `a22cf8ecf228dae34ba6961c0eab026e03c4027c`. Its successful route is direct
  Hexagon V66 HTA execution through `npu-power` → `npu-pas` →
  `msm_npu attach=1` → QAIRT 2.52 QNN HTA. CDSP supplies an AOSS QMP handle but
  does not execute the model; FastRPC/SNPE/TFLite/NNAPI are not the working
  route.
- Reference-reported evidence includes 100 simple-context executions, native
  float numerical correlations, and full YOLO-Fastest execution. These are not
  Omarchy results. The final reported HTA latency is about 44-46 ms/frame,
  versus 30.61-31.64 ms for the CPU NCNN detector, with fewer detections. The
  reference therefore keeps CPU NCNN as its production default.
- The reference is not fully optimized: the model hits an approximately
  267 µs/node wall, has 54 unfused activation nodes, uses fixed clocks and one
  effective power level, polls HFI every 5 ms, and lacks useful thermal
  throttling, idle power collapse, real bus/devfreq support, and coordinated
  lifecycle recovery. The optimization plan prioritizes Conv+activation fusion,
  persistent whole-graph contexts/buffers, native tensors, real IRQ/DCVS/
  interconnect/thermal/runtime-PM support, and accuracy/energy benchmarks.
- N0 is a hard provenance gate: the reference's imported `msm_npu` snapshot has
  no precise source-revision manifest and its kernel package checkout is
  unpinned. Resolve those before importing code. Proprietary firmware, QAIRT,
  Android libraries, models, and generated contexts remain outside git.
- `scripts/npu-enable-pmos.sh` was a comment-only stub whose test checked only
  its shebang. It now exits 3 with "not implemented; no action taken", and its
  test runs in `tests/all`, so the placeholder cannot report false success.
- Host-only checks on 2026-11-20: `tests/boot-method`, the kebab device package
  test, and the chainload syntax checks passed. On 2026-11-21 the complete
  `tests/all` suite passed, with its documented missing-fixture/tool skips.
  `git diff --check` also passed. No kernel build, device probe, module load,
  reboot, flash, or other hardware action was performed.

## Hardware facts (from pmOS / mainline DTS, 2026-11-10)

- SoC: Qualcomm SM8250 (Kona). ABL getvar product: `kebab` or `kona`.
- Codename: kebab. Mainline compatible: `oneplus,kebab`, `qcom,sm8250`, `qcom,kona`.
- Kernel DTB: `qcom/sm8250-oneplus-kebab.dtb` (mainline).
- Display: 1080x2400, Samsung AMB655X panel (simple-framebuffer at 0x9c000000,
  0x2300000, no-map).
- Touch: Synaptics S3908 on I2C13 @ 0x4b (interrupt TLMM 39, reset TLMM 38).
- Battery: 4500 mAh (19.575 Wh), 4.35 V max. Fuel gauge: TI BQ28Z610 on I2C16
  @ 0x55.
- Wi-Fi / Bluetooth: Qualcomm QCA6390 (qca6390_pmu / qca639x).
- Audio: Qualcomm WCD938x (sound model "OnePlus 8T").
- USB: Qualcomm DWC3 (OTG works on the mainline DTB).
- Storage: UFS. Boot: header v2 (Omarchy uses qcom-abl header v4 chain-loader).
- RAM: reserved-memory regions per sm8250-oneplus-common.dtsi (removed_mem,
  camera_mem, wlan_mem, ipa_fw_mem, ipa_gsi_mem, gpu_mem, npu_mem, video_mem,
  cvp_mem, cdsp_mem, slpi_mem, adsp_mem, spss_mem, cdsp_secure_heap,
  framebuffer_mem, ramoops).

## Boot method

qcom-abl: ABL refuses header v2 under `fastboot boot` and ignores a ramdisk in
an uploaded v4 boot.img. Omarchy uses the two-stage kexec chain-loader
(`device/kebab/chainload/`, `tools/dodge-chain`) to reach our DTB without
flashing vendor_boot.

## pmOS reference (working Linux on this hardware)

- Kernel: `linux-postmarketos-qcom-sm8250` (mainline-based, sm8250).
- Device: `device-oneplus-kebab` 6-r1, testing tier.
- Flash: fastboot; writes boot -> `boot` and rootfs -> `userdata` sparse.
- dtbo: separate manual flash of the stub built from
  `sm8250-oneplus-kebab-empty.dts` (pmaports MR !2420).
- vbmeta: disabled (flags 3) before custom boot.
- Header v2, dtb `qcom/sm8250-oneplus-kebab`.
- USB net: 172.16.42.1/24 on usb0 (CDC NCM), host 172.16.42.2.
- Kebab power/reboot: hold Volume Up + Volume Down + Power for ~15 s.

## Omarchy status (2026-11-10)

- Port scaffold created: device.conf (qcom-abl), chainload/, device package skeleton.
- No kernel build, no device package build, no flash performed.
- Next: kernel build for sm8250 (DTB + config), device package build, gated
  bring-up plan.

## Kernel prerequisites (checked 2026-11-11, blocks the DTB build)

- The kernel tree (`~/omamobile-kernel/linux`, `omamobile` branch) has sm8250
  SoC support but no `sm8250-oneplus-*` board files, and there is no
  `omamobile-kebab` branch. Branching is the maintainer's call (AGENTS.md §2).
- The four reference files in the worktree at `kernel/arch/arm64/boot/dts/qcom/`
  (`sm8250-oneplus-kebab.dts`, `-common.dtsi`, `-instantnoodlep.dts`,
  `sm8250.dtsi`) belong in a kernel worktree/branch, not in this repo; their
  includes resolve against the tree's bindings and pmic DTSIs, and the full
  set compiles warning-free under the tree's dtc 1.7.2 (checked 2026-11-11).
  But the reference `sm8250.dtsi` is newer than the tree's (5-cell `iommu-map`,
  `fastrpc_mem` rename, scm include), so the kernel side needs the newer SoC
  file too, not just the three oneplus files: the board set fails against the
  tree's `sm8250.dtsi` with `Reference to non-existent node or label
  "q6usbdai"` (present once in the reference SoC file, absent from the tree).
