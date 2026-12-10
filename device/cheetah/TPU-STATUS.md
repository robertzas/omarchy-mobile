<!-- SPDX-License-Identifier: MIT -->
# Edge TPU (Janeiro) on cheetah: status

Updated 2026-12-04. Older entries (rev 1-267, R30): [TPU-ARCHIVE.md](TPU-ARCHIVE.md), detail in TPU-HISTORY.md.

## CP4A install test (2026-12-04 00:25Z, pass; PR amended)

PR robertzas/omarchy-mobile#1 amended to one commit `37f1c9b3` (omamobile-tpu 0.1.29, CP4A; title and body updated),
force-pushed with lease after test/all, tests/install-guided, device-cheetah test/all and pr-check passed.
Wipe-and-install from the CP4A zip only (owner's go 2026-12-03): omamobile-tpu 0.1.29 built (`--local cheetah`), new root
image, images from `out-tpu-fresh` (series kernel `g18eefd2dfc46`); dry run, then the install (reinstall, userdata
erased). Step 9 stopped on the known CP4A camera HAL gap (`extract-camera-data`: unknown HAL version); went on without
the camera modules (venv set aside, `PYTHONNOUSERSITE=1` on the installer itself, then the venv put back).
**Step 10 took the TPU from the install's own CP4A image (no second download, no `tpu_zip` in the record)**; firmware
`38cd904a…` loads as `1.0 979392443`; check: **Edge TPU [ok]**, self-test re-run by hand ok (median 1114 us).
Same two [!!] as the CP2A install (boot-success, sitd; first-boot units), not TPU. New radio backup
`~/omamobile-backup/cheetah-radio-backup-20261203-1712`. Logs (hold the serial: never commit):
`~/omamobile-kernel/tpu-pr-out/guided5*.log`.
Phone now: fresh install, series kernel, no camera data, default idle/auto-sleep (not the owner's daily setup).
Next (owner): restore the daily setup (charge-limit kernel gddf80699f98b-dirty, camera data, idle.lock 50, auto-sleep
off)?; delete the laptop's CP2A zip?; kernel series onto linux-omamobile + release.

## CP4A switch (2026-12-03 late, phone-tested; uncommitted in the PR worktree)

Owner: replace CP2A with CP4A.261105.040.A1 outright (no dual support). Done in the PR worktree
`/tmp/claude-1000/s/510200403983/scratchpad/tpu-pr` (branch `cheetah-tpu-stack`); diff kept at
`logs/tpu/claude-20261203-cp4a/cp4a-switch.diff`. Changes: `tpu-compile.c` version patch moved to CP4A's compiler
(entry 0x7f542c; cache key `ldr w20,[x0,#0x48]` at 0x7f5cac, config `ldr w0,[x21,#0x8]` at 0x801984; the
version switch at 0x1247560 still maps 14 -> v5_config, CP4A also refuses versions >= 31 except 255),
`tpu-provision` VALIDATED, `device.conf` TPU_BUILD, README, extract-vendor-chroot comment, INSTALL-GUIDED table,
omamobile-tpu 0.1.29 (factory-builds.json already has CP4A). The server needed no change: every util symbol it
imports exists in CP4A's runtime. test/all, tests/install-guided, pr-check pass.
**Phone (boot a028140c, kernel gddf80699f98b-dirty):** CP4A tree provisioned with --replace (old tree
chroot.prev-20261203-162038, CP2A firmware kept .prev), CP4A firmware `1.0 979392443`; new tpu-compile-a14 copied
by hand into /usr/lib/omamobile-tpu/bionic (package build from the new source; CP2A binary at
/var/lib/omamobile-tpu/tpu-compile-a14.cp2a.bak). Self-test recompiled by the CP4A compiler: ok, 0.788 macaw, ~1 ms.
**All 5 S3 models: outputs bit-identical to the CP2A golden.** S7 boot check: 100/100 cycles (p50 9.9 / p99 41.7 ms),
2-min soak 72,805 inferences 0 bad, max 69 C; 2 known "LPM shutdown failure, attempt to recover" lines (charging).
Logs: `logs/tpu/claude-20261203-cp4a/`. Next: commit/amend into the PR (owner's go), re-run a guided install from the
CP4A zip only, then the phone can drop the CP2A zip.

## Kernel series (2026-12-03, built, checked and phone-tested)

Draft branch `omamobile-tpu-series` in `~/omamobile-kernel/wt-tpu-series`, 16 commits on kernel-2026.11.24, local only,
no Signed-off-by (the owner signs off), `Assisted-by: Claude:claude-opus-5-5`. The tested worktree `wt-tpu-20261202`
is untouched. Order: dt-bindings (pd-samsung gs201-pd, gs101-dtzpc gs201, sysmmu-v8 + sysmmu-group), iommu (Google's
driver verbatim from soc/gs 057ab18, port, VIDs as PASIDs), acpm set_policy, gsa TPU commands, binder fixed secctx,
edgetpu (Google's janeiro verbatim ae39d75 + 6 soc/gs headers, port, pm_runtime_get_sync fix, ACPM shim, BLK_TPU
save/restore, map_sgt from the default domain), gs201.dtsi TPU nodes.
Dropped vs the tested tree: drivers/gxp and its DT node/reserved-memory split, gsa_authenticate_image (GXP only),
max77759_charger, the 815-line gs201.h IRQ header (DT uses GIC_SPI numbers; DTB identical apart from GXP and phandles),
the no-op gs101-pmu.yaml if/else refactor. Restored: the zumapro GSA compatible and Kconfig text the old base had lost.
Moved `sysmmu-group` to the root (dtbs_check: simple-bus child needs ranges). JANEIRO `depends on PM` (Google's
`select PM` is a recursive dependency here) and on EXYNOS_ACPM_PROTOCOL.
Checks: every commit from the iommu port on builds (bin/omamobile kernel, dev fragment); W=1 clean for edgetpu,
iommu, soc/google, firmware/samsung, android; dt_binding_check passes for the new bindings (dtschema 2026.9 in
`$SCRATCH/dtvenv`; the base's gs101-pmu.yaml else-without-then error is pre-existing, left alone).
Known gate failures for the owner to decide: kernel-pr-check's checkpatch ERRORs are all in the two verbatim imports
(Google's code; 2 are X-macro false positives), sign-offs missing by design; dtbs_check: `google,darwinn` has no
binding and Google's `sysmmu,`/`edgetpu,`/underscore property names are not valid vendor prefixes (renaming them
means changing Google's drivers). Build output: `~/omamobile-kernel/out-tpu-series`.
**Phone test (laptop 2026-12-03; phone clock reads 12-01):** pushed the series (`7.3.0-rc6-omamobile-push1-g9d4bee98df26`,
boot c04cece8): stack up 5.6 s after kernel start, TPU off until a client, self-test ok (0.788 macaw, 1.0 ms), golden
outputs bit-identical, 100 cycles + 1000 cycles all pass (p50 10.2 / p99 42.2 ms), 2-min soak 64,162 inferences 0 bad.
New in the log: `edgetpu janeiro: LPM shutdown failure, attempt to recover` 4 times in 1,225 power-downs (Google's
forced-shutdown path; outputs stayed correct). Not a series regression: the series has the base max77759 driver without
`charge_limit`, so that boot charged (500 mA input), while every tested-kernel boot ran battery-only (charge limit
`force` above 50 %): 0 in ~2,600 power-downs over 24 boots. A/B on the tested kernel with charging (`charge_limit`
auto, boot 85fea197): 1 in 1,101, 1000/1000 pass. So the LPM shutdown retry shows up while charging, on both kernels.
Earlier S7 1000-cycle checks read `dmesg`, which had rotated: check `journalctl -k -b`.
Phone left on the tested kernel (`…-gddf80699f98b-dirty`, boot 85fea197) with the charge limit restarted, because the
series lacks the (non-TPU) charger change the charge-limit service needs.
Next: the owner reviews/signs off the series (or asks for changes); then the omamobile PR (TPU files only).

## PR cleanup (2026-12-03, done; S7 re-run passes on the final build)

Evidence: `logs/tpu/claude-20261203-cleanup/` (`before/` = every file as it was, `phone/boot-7fd653b2.txt`,
`MANIFEST-clean`, `SHA256SUMS-after`). Bring-up files moved (not deleted) to
`logs/tpu/bringup-archive-20261203/` (96 tools, 3 tests, gxp-*/tpu-test overlays, tpu-k1.patch,
tpu-vintf-manifest.xml, docs/DETECTION-ACCURACY.md; README.txt says how to restore one).
- **`tools/edgetpu-run.c` 4740 -> 611 lines: the server only** (graph registration, the fd 3/4 protocol, power
  state, idle wakelock). Gone: every bring-up mode, the open/mmap/ioctl interposers (pass-through under the old
  env flags), the AServiceManager hook (never exported, so it was dead), `libdarwinn_hal` (no longer linked or
  loaded). No env flags but `TPU_POWER_STATE`, `TPU_IDLE_MS`, `TPU_SERVE_VERBOSE`; `tpu.py` sends none of the old ones.
- **`tools/tpu-compile.c` 668 -> 320 lines**: the exit/_exit/abort backtraces, the Pixel 8 CP3A profile, the
  `COMPILER` override and the cache fallback removed; the two version patches now refuse a compiler that is not the
  validated build. Graphs of all five S3 models byte-identical to the old compiler's.
- **Shims**: the SHIM-LOADED / SELINUX-SHIM markers removed; the log shim reads `%d`/`%u` without `l` as int.
- **`extract-vendor-chroot -p edgetpu` trimmed to what the clients map** (memory maps of the server, the
  compiler and tpu-svcwait on the phone): runtime, compiler, stats/app-service/metrics libraries, servicemanager,
  libbinder_ndk, liblog, the VINTF dirs and the firmware. No vendor service, Tachyon, power HAL, build.props,
  powerhint/task_profiles. 186 -> 105 files, 83 MB; firmware unchanged.
- **Tree takeover keeps `/data`**: `omamobile-tpu-stack`'s adopt moves the old tree's `/data` (compiled graphs,
  the self-test's files) into the new tree; `tpu-provision` always leaves the tree pending and lets the stack take it
  over (started now if not running); the unit also starts for a pending tree (`ConditionPathExists=|`). Before, a
  `--replace` lost the self-test's model and the offline phone could not fetch it again. `test/all` checks adopt.
- `omamobile-tpu` 0.1.26 (installed on the phone), device-cheetah unchanged on the phone (see Next).
- **Phone results** (kernel S6 build, boot 7fd653b2 then 1e312eef): trimmed chroot adopted at boot, stack up 5.5 s
  after kernel start, TPU off until a client; golden outputs of the five models bit-identical; 100/100 power cycles
  (first request p50 11.0 / p99 35.6 ms); 2-min 5-model soak 60,399 inferences, 0 bad, max 89 C, cooling state 2;
  kernel log clean (the 5 hits are `ramoops` lines). Second takeover (1e312eef): `/data` carried over, self-test
  ok offline (0.788 macaw, 1.0 ms median). Phone `.bak` files (old server, patched power HAL) deleted.

### Next steps (PR)
1. Kernel series on linux-omamobile (base kernel-2026.11.24, `wt-tpu-20261202` uncommitted): split into upstream-
   style commits without max77759_charger and drivers/gxp; the owner signs off. Fold `device/cheetah/kernel.config`
   (TPU symbols) into `kernel/configs/omamobile.config` or the device fragment as the release expects.
2. omamobile PR, TPU files only: `packages/omamobile-tpu`, the 8 kept tools (`edgetpu-run.c`, `tpu-compile.c`,
   `tpu-build-client`, `tpu-provision`, `tpu-svcwait.c`, `android-log-stderr.c`, `android-selinux-allow.c/.map`),
   `extract-vendor-chroot`, `tools/phone-provision` + `tests/phone-provision` (TPU part), `device.conf` (omamobile-tpu,
   tpu-enable), `overlays/tpu-enable.dtso`, device-cheetah's `omamobile-tpu.conf` blacklist + its test lines, TPU-PLAN.
   **Not in it** (other work in this worktree): device-cheetah bootctl 3.19 and charge-limit, raven bootctl,
   omarchy test, factory-builds.json, AGENTS.md authorization lines, VIDEO-PLAN, prompt files. device-cheetah needs a
   version bump of its own for the blacklist alone. Run `tools/pr-check` and `tests/packages` before pushing.
4. Phone leftovers to clear with the owner's ok: `/var/lib/omamobile-tpu/{app-compile,capture*,chroot-a14,
   chroot.prev-*,models,system-lib64-before-cp3a.tar}` and device-cheetah 0.1.61's masked `omamobile-tpu.service`.

## S7 (2026-12-03, pass): reliability on the S6 code

Owner (2026-12-03): S7 before the PR cleanup. Kernel S6 build, `omamobile-tpu` 0.1.24, boots 1988c04c, 59e59c23,
bf23b2be, 396439a5. Scripts and logs: `logs/tpu/claude-20261203-s7/` (`s7.py`, `s7-run.sh`, `s7-boot.sh`, `results.txt`,
`phone/`). Five S3 models; golden = sha256 of every output per model from the first run, compared bit-exact in every boot.
- **1000 power cycles** (one boot): TPU runtime-suspended and genpd `tpu` off before every request and again after it,
  models round-robin, all servers restarted every 100 cycles: 1000/1000, 0 bad outputs, 0 errors; genpd offs +1100;
  first request after power-up p50 10.9 / p99 41.7 ms.
- **30-min soak**: 5 processes back to back at 1066 MHz: 1,063,774 inferences, 0 mismatches; tpu-thermal max 84 C; TPU off after.
- **3 reboots** (`systemctl reboot`, as D5's "cold boots"; a power-off needs the button): no fastboot landing, stack up
  5.3-5.4 s after kernel start, TPU off until a client, self-test ok, golden outputs bit-identical across boots, 100 cycles
  and a 2-min soak each (89-90 C, the 90 C trip throttled to cooling state 1-2, outputs unchanged).
- Whole-boot kernel journals: 0 oops/WARNING/IOMMU fault/edgetpu error.
- Observation: Google's driver logs 4 info lines per power cycle (stock prints, kept); 1100 cycles rotate the ring buffer,
  so check `journalctl -k -b`, not `dmesg`.

### Next steps (PR)
1. PR cleanup (S6 "Next steps" item 2): `tools/edgetpu-run.c` down to the serve path, `tools/tpu-compile.c` debug prints,
   `extract-vendor-chroot` edgetpu profile trim, bring-up `tools/android-*.c` out, device-cheetah 0.1.62, delete the
   power HAL and server .bak files, tpu-provision `--build-only` and compare.
2. After the cleanup, re-run `sh /root/s7/s7-boot.sh` (golden, 100 cycles, 2-min soak) on the final build and one reboot.
3. Kernel series without max77759_charger and drivers/gxp.

## S6 (2026-12-03, partial): the TPU's clock, the thermal policy, latency

Kernel S6 build (`wt-tpu-20261202`, uncommitted; release string unchanged `…-gddf80699f98b-dirty`; pushed 2026-12-03,
boot 1988c04c), `omamobile-tpu` 0.1.24 (built on the phone, pacman -U). Logs and numbers:
`logs/tpu/claude-20261203-s6/results.txt`.
- **The TPU ran at 226 MHz for every inference before S6.** The runtime sets the TPU level per request
  (`DarwinnApi2_InferenceRequest_SetPowerState`) and the firmware picks its DVFS level from it; our server never
  called it, so the firmware stayed at its lowest level. The server now sends `TPU_POWER_STATE` (default 7 =
  1066 MHz, Janeiro's nominal and highest; 3..7 accepted, 0-2 are refused by the runtime, 8 is overdrive and falls
  back); `omamobile-tpu-run --power min|low|medium|max`. Device time min -> max: deeplab 27.3 -> 8.0 ms,
  efficientnet-S 6.1 -> 2.0, inception v1 4.9 -> 1.8, mobilenet v1/v2 2.9 -> 1.6; outputs bit-identical across
  levels; self-test 2.4 -> 1.0 ms. The new server binary was copied into the phone's chroot by hand
  (`tools/tpu-build-client`; old one at `/var/lib/omamobile-tpu/edgetpu-run-iova.0123.bak`, delete when done).
- **Thermal.** At 1066 MHz, five parallel deeplab clients heat `tpu-thermal` from 40 to 65 C in 200 s (levels off).
  The cooling device could not throttle: the ACPM shim emulated stock's policy by clamping Linux's own rate vote,
  which the firmware's level requests ignore (policy 226 MHz: still 7.7 ms). Stock's `exynos_acpm_set_policy`
  is an ACPM DVFS POLICY_REQ (type 4) that ACPM applies to every request. Added `acpm_dvfs_set_policy` to the
  upstream ACPM DVFS ops (`drivers/firmware/samsung/exynos-acpm-dvfs.c`, a `set_policy` op), and the shim sends it
  while the TPU is on (and after each power-up's first rate request; never with pd_tpu off). Policy
  1066/627/226 MHz -> deeplab 7.8/11.6/26.8 ms. DT: `tpu-thermal` gets a passive trip at 90 C (hyst 5,
  Google's gs201 control temperature) mapped to all of `tpu_cooling`; critical 110 kept. `emul_temp` ramp to
  105 C: cooling state 6, deeplab 26.8 ms; released: state 0, 7.8 ms. 0 Oops/WARNING.
- **Not done: the firmware's bus floor.** Its PM_QOS reverse-KCI reaches `exynos_pm_qos_update_request`, an empty
  macro here. MIF already runs at its top mainline level (2028 MHz); INT at 200 MHz. An experiment module holding
  INT at 400 MHz gained 0-15 % (mobilenet v1 1.50 -> 1.27 ms, deeplab 8.78 -> 8.25). INT is shared with the camera
  (csis `clk_set_rate`s it), so this stays a documented gap rather than a cross-subsystem change.
- Checks: checkpatch --strict clean (ACPM diff, edgetpu-acpm.c, the dtsi diff), W=1 clean for
  drivers/firmware/samsung and drivers/edgetpu. Slot B and modules before S6:
  `~/omamobile-kernel/slotb-backup-20261203-s4-gddf80699/` (hashes match the partitions).
- **PR split note:** the ACPM `set_policy` op is its own commit ("firmware: samsung: acpm: add the DVFS policy
  request") ahead of the edgetpu series; the dtsi trip with the TPU DT commits.

### Next steps (S6 rest, S7, PR)
2. PR cleanup *before* S7, so S7 runs on the final code: `tools/edgetpu-run.c` down to the serve path,
   `tools/tpu-compile.c` debug prints, `extract-vendor-chroot` edgetpu profile trim, bring-up `tools/android-*.c`
   out, install device-cheetah 0.1.62, delete the power HAL .bak and the server .bak; re-run tpu-provision
   `--build-only` and compare.
3. S7 on the final code: 30-min soak, 3 cold boots, 1000 power-down/up cycles.
4. Kernel series without max77759_charger and drivers/gxp.

## Current state (2026-12-03, S4): kernel and userspace done, checks remain

**Kernel (uncommitted in `wt-tpu-20261202`, boot d07cd907, release string unchanged `…-gddf80699f98b-dirty`).**
drivers/edgetpu is now Google's janeiro source (`~/omamobile-kernel/edgetpu-janeiro`, ae39d75) plus only: the 6.1->7.3
API ports, the IRQF_ONESHOT fix, `pm_runtime_get_sync() < 0` checks, the ACPM shim (edgetpu-acpm.c, now only through the
node's new `samsung,acpm-ipc` phandle: fallback by compatible removed), the PASID/default-domain map fix, the fault
handler port, and S1's pd_tpu save/restore (janeiro-platform.c). Removed: KCI_SEND ioctls, all kci_*/cmdq/viiq/
image_config debugfs and the low-memory payload paths, the VII setup rewrite (`vii_setup_rewrite`), `adopt_running_fw`,
the "block already powered" skip, `janeiro_dump_state`, `janeiro_lpm_up_after_start`, the K1 refusal, `kci_timeout_ms`,
`kci->cur_seq = 0`, the msleep(50) before the handshake, the telemetry "all levels" change, the dma-buf read helper and
every bring-up etdev_info (IRQ paths included). GSA: `tpu_cmd_mbox` removed (Trusty only), TPU cmd/unload prints dev_dbg.
binder.c: the three per-transaction pr_info removed; the no-LSM synthetic secctx kept (needed without SELinux).
SELinux removed from omamobile.config (back to HEAD; owner: no non-TPU changes, SELinux stays as upstream).
device.conf: `gxp-probe gxp-iommu` dropped from DTB_OVERLAYS (GXP is not built). Pre-S4 diffs:
`logs/tpu/claude-20261203-s4/kernel-wt-before-s4.diff`, `kernel-vs-base-before-s4.diff`; S1 slot B + modules backup:
`~/omamobile-kernel/slotb-backup-20261203-s1-gddf80699/`.

Results (logs `logs/tpu/claude-20261203-s4/`): stack up at boot, LSM `capability,landlock`; self-test 0.788 macaw,
2.3 ms median; pkgboot 300/300 + restart 300/300, 0 IOMMU faults, 0 oops/WARN; dmesg quiet (no binder flood).
Detector round trip 17.4 ms mean vs S2's 12.9: CPU clock, not the kernel: with `performance` on policy4/6 it is
11.1 ms. The S2 number was helped by the binder print flood keeping cores warm. S6 item: a uclamp/boost hint for the
server (stock's power HAL does it through vendor_sched, which mainline lacks).

**Userspace (`omamobile-tpu` 0.1.22, built on the phone, installed with pacman -U; boot 04fb1bbf).** Owner decision
(2026-12-03): minimal stack. The TPU's clients (libedgetpu_util in the server: detector, self-test) need exactly one
Android service, the vendor service manager on /dev/vndbinder (util looks up a stats service there, skips metrics when
absent, and waits for ever without a context manager). Tested in boot d07cd907: power HAL, Edge TPU vendor service and
Tachyon service can all be absent (`logs/tpu/claude-20261203-s4/service-need*.txt`); without the lazy-service shim those
two exit when idle, as on stock. So the chain (`stack/tpu-chain-exec.sh`) now starts only Google's servicemanager,
unpatched, with `libselinuxshim` (required: it aborts without) and `liblogstderr` (logs); `libpropsshim` is not needed
(`sm-shims.txt`). Readiness: `tools/tpu-svcwait.c` (NDK, dlopen libbinder_ndk, `AServiceManager_checkService`
poll; built `-fno-stack-protector`; on the system side it would need libselinuxshim). Kills by pidfile
(`/run/omamobile-tpu/sm.pid`, checked against `/proc/PID/root`); `omamobile-tpu-stack stop` = unit ExecStop.
tpu-exec.py: env passthrough list removed, writes pidfiles (PIDDIR). Retired: `bin/omamobile-tpu` reporter and its
status/gate/selftest units (`logs/tpu/claude-20261203-s4/retired/`). tpu-provision: no power HAL patch; builds only
logstderr, selinuxshim, tpu-svcwait, tpu-compile, the server (not run end to end: needs factory zip + NDK).
The phone chroot's power HAL is the unpatched original (`19dd2e4c`; patched copy at
`/var/lib/omamobile-tpu/power-hal-patched-4b0a7e2c.bak`, delete when done); `tpu-svcwait` was copied in by hand.

Results: in-boot restarts exact (one process, no duplicates); cold boot 04fb1bbf: stack ready 5.5 s after power-on
(was 16.7 s), only `servicemanager /dev/vndbinder` runs, TPU suspended, self-test ok, pkgboot 300/300 + restart
300/300, 0 IOMMU faults, 0 oops/WARN (`coldboot-0.1.22.txt`). No fastboot landing on `systemctl reboot`.

**S4 checks (2026-12-03, pass).** `W=1` build of drivers/edgetpu, drivers/soc/google, drivers/android in a fresh
`out-tpu-20261203-w1` (same .config): no warning in edgetpu, gsa or binder (only aoc_alsa_compr.c's two pre-existing
-Wformat). checkpatch --strict: the S4 cleanup diff (HEAD..worktree, edgetpu) clean; edgetpu vs Google's source
(ae39d75) has findings only in `drivers/edgetpu/include/soc/google/*.h`, verbatim copies of Google's soc-gs headers;
gsa/binder/dts/bindings vs base: DT_SPLIT_BINDING_PATCH (split in the PR), MAINTAINERS (gsa_tpu.h) and binder's
`static char synthetic_secctx[]` (must stay non-const: `lsm_context.context` is `char *`). Logs:
`w1-build.log`, `checkpatch-edgetpu-vs-google.txt`. **PR scope note:** the branch vs kernel-2026.11.24 also carries
non-TPU changes that must stay out of the TPU series: `drivers/power/supply/max77759_charger.c` (charge_behaviour,
the charge-limit work, in 007385773) and `drivers/gxp` (GXP is not built).

## S3 (2026-12-03, pass): the TPU as an OS capability

Owner (2026-12-03): "I just want the capability to use the TPU, no libraries or anything, leave that to the
user; a 100 % fully functional OS capability." S3 redefined (TPU-PLAN "Goal"): no client library, daemon, CPU
fallback or consumer. `omamobile-tpu` 0.1.23 (built on the phone, pacman -U; boot 04fb1bbf, same kernel):
- Removed: the detector (sidecar, executor, protocol, SSD post-processing, recorded backend, client), its unit,
  the Frigate plugin and their tests (copies in `logs/tpu/claude-20261203-s3/retired/`); the stack's boot-time
  compile of the detector graph; `tpu-provision --model-zip` (and its LiteRT Python need) and
  `phone-provision --tpu MODEL.zip` (now a plain `--tpu` with the factory image). python-pyzmq dropped.
- Added: `/usr/lib/udev/rules.d/70-omamobile-tpu.rules` (`/dev/janeiro` group `render` 0660, stock's ueventd
  is 0660 system:system; it was root:<user> by a bring-up chown); `omamobile-tpu-compile MODEL` and
  `omamobile-tpu-run MODEL|GRAPH INPUT [-o DIR] [--repeat N] [--json]` (`lib/omamobile_tpu/{tpu,run}.py`:
  graphs cached by model SHA-256 in the chroot's `/data/omamobile-tpu/cache`; a refusal prints the compiler's
  own error lines, the full log kept next to it). README documents the server's fd 3/4 protocol for own clients.
- Results (`logs/tpu/claude-20261203-s3/results.txt`): self-test ok (2.4 ms). Compiled on the phone: Coral's
  mobilenet v1/v2, inception v1, efficientnet-edgetpu-S (all quantized) and deeplabv3 mnv2; all give "military
  uniform" for grace_hopper (0.906/0.933/0.827/0.184), deeplab finds a person (class 15); 20 runs each
  bit-identical (2.8/4.0/6.4/7.8/49.6 ms). 5 processes x 300 runs at once: 0 unstable, same answers, no
  fault/oops, TPU suspended after. Refused with the compiler's diagnosis: SSD v2 with
  `TFLite_Detection_PostProcess` and Coral's `*_edgetpu.tflite` (`tfl.custom` not supported on DarwiNN).
- Limits (documented): root only (Google's runtime runs in the chroot); one input tensor; the model must go on
  the TPU whole.
- Phone clock reads 2026-12-01 (about 1.5 days behind; no network time). Not TPU-related.

### Next steps (S6, S7, PR)
1. S6: thermal limits through `tpu-thermal`. Latency on schedutil vs `performance`
   (S4 note) is now the user's: no server of ours to boost.
2. S7 on the final code: 30-min soak (`omamobile-tpu-run --repeat` or `s3-check.py`), 3 cold boots, 1000
   power-down/up cycles (`omamobile-tpu-classify --interval 1.2`).
3. PR cleanup: `tools/edgetpu-run.c` (4.7k lines of bring-up) down to the serve path; `tools/tpu-compile.c`'s
   debug prints (doubled stdout/stderr, `lr base off` trace); `extract-vendor-chroot` edgetpu profile trimmed
   to what servicemanager, util, the compiler and the server map; install device-cheetah 0.1.62; delete the
   power HAL .bak; bring-up `tools/android-*.c`, `tpu-detector-assets.py`, `tflite-strip-postprocess.py`
   out of the PR; kernel series without max77759_charger and drivers/gxp.

## S5 (2026-12-03, pass): s2idle with the stack up

Boot 04fb1bbf, same kernel and `omamobile-tpu` 0.1.22, stack and detector up, modem and AoC off by their latches,
on the charger, `omamobile-sleepd` inactive. Script `/root/s5-cycle.sh N SECS OUT` (copy in the log folder):
`rtcwake -m no -s SECS` then `systemctl suspend` (logind, hooks apply), wait for `suspend_stats` to move, then
the detector check (300 frames over IPC) and `omamobile-tpu-selftest`. Logs `logs/tpu/claude-20261203-s5/`.
- 1 + 3 + 20 + 2 cycles at 30 s and 1 at 600 s: every sleep entered (`suspend_stats` success 27, the first woken by
  touch, IRQ 98 spi0.0, the rest by the RTC, IRQ 109, RTC elapsed 34-35 s / 604 s). TPU runtime-suspended before
  each sleep with the detector's fd open (no wakelock held when idle). After every wake: detector 300/300 identical,
  self-test ok (median 2.5-2.8 ms). 0 IOMMU faults, 0 oops/WARN in the boot.
- Busy (`s5-busy.sh`, 3 attempts): a client mid-inference holds the wakelock, and Google's `edgetpu_pm_suspend`
  refuses ("cannot suspend with power up count = 1", -EAGAIN, `last_failed_dev` 1ce00000.janeiro; each attempt
  counts 2 fails): stock behaviour. The inference finished 300/300 identical, and the next idle sleeps succeeded.
- Not covered: the shell's auto-sleep path (`omamobile-sleepd`, off on this phone) and sleeps with the modem up.

### Next steps (from S5)
1. (done) S4 checks, S5.
2. Optional trim: `tools/extract-vendor-chroot` edgetpu profile still extracts the power HAL, vendor and Tachyon
   services and their libraries (unused now); trim to what servicemanager, util, the compiler and the server map
   (re-derive from `/proc/PID/maps`), then re-run tpu-provision `--build-only` and compare.
3. tools/android-*.c shims other than selinux-allow and log-stderr are bring-up only: not part of the PR.
4. TPU config lives in the untracked device/cheetah/kernel.config fragment: the PR moves it to the release config.
5. Install device-cheetah 0.1.62 when a build with staged boot files is at hand; delete the power HAL .bak.
6. S3 (TPU-PLAN "Goal"): any Edge-TPU-compiled TFLite model through one documented path (library or daemon),
   several clients at once, CPU fallback; today only the SSD detector goes through the server. Start by reading
   how the server/sidecar load a model and what the self-test uses, then design the general path.
7. Then S6 (latency: uclamp/boost hint for the server; with `performance` on policy4/6 the detector is 11.1 ms vs
   17.4 ms on schedutil), S7, PR (keep max77759_charger and drivers/gxp out of the kernel series).

## Previous state (2026-12-03, S2): the stack starts at boot, TPU off until a client; reboots boot

Kernel as S1 (`omamobile-tpu-20261202`, uncommitted), `omamobile-tpu` 0.1.21 (built on the phone, installed with
pacman -U, D6 recipe), boots f31631bc and 9156a61e. Logs: `logs/tpu/claude-20261203-s2/`.

**What changed.**
- `omamobile-tpu-stack.service` is enabled by a vendor wants link (as device-cheetah's units; `systemctl mask
  omamobile-tpu-stack` keeps it off; `systemctl is-enabled` says "disabled" for such units, boot-success too). Inert
  until the chroot exists. Ordered `After=omamobile-aoc.service omamobile-fp.service`: Trusty is shared, and the fp
  unit's condition (`/dev/trusty-ipc-dev0`) is decided before the stack loads Trusty.
- The fixed waits (Trusty 30 s, GSA 5 s, janeiro 30 s) were padding: on boot 9dc4776e Trusty answered, GSA bound and
  janeiro probed within milliseconds of each modprobe. Now polled: `/dev/trusty-ipc-dev0`, the google-gsa binding,
  `/dev/janeiro` (caps 20/10/20 s). The stack's start: 77 s -> 12 s (4.8 s -> 16.7 s after power-on); the rest is
  the chain's own sleeps (~11 s, `tpu-chain-exec.sh`).
- K1 support removed: `tpu-hold` (both copies), device-cheetah's `omamobile-tpu.service` and its wants link, the
  stack's spent-boot logic. The stack refuses a kernel whose janeiro node has no `power-domains` (read from
  `/sys/bus/platform/devices/*.janeiro/of_node`, present before the module loads). Retired files:
  `logs/tpu/claude-20261203-s2/retired/`. device-cheetah bumped to 0.1.62 in the tree but **not installed on the
  phone** (its install needs the staged boot files); the phone still has 0.1.61's masked `omamobile-tpu.service` and
  `/usr/bin/tpu-hold`, both inert.
- `tools/tpu-provision`: no longer refuses a running stack. Stack not running: the tree goes in place and the stack
  is started. Stack running (a `--replace`): the tree waits in `chroot.new` with `.omamobile-tpu-pending`, and the
  stack's `adopt()` swaps it at the next start, before it mounts `/dev`, `/sys` and `/proc` into the chroot
  (renaming a mounted chroot would leave rbind mounts under `chroot.prev-*`, where an `rm -rf` reaches the real /dev).
  Locally tested; not run on the phone (needs the factory zip and NDK).
- `omamobile-tpu` reporter: `TPU_PLATFORM`/`TPU_DEV` overrides so its gate test doesn't read the build machine's
  TPU (makepkg's check() failed on the phone). The reporter and its status/gate/selftest units are K1-era bring-up:
  retire in S4.

**Results.**
- In-boot: `systemctl stop` then `start` of the stack on 9dc4776e (vendor services restarted, janeiro kept): up in
  12.0 s, Coral self-test 5/5 (0.788, 2.8 ms), 0 kernel warnings. Restarting the stack mid-boot is fine on pd_tpu.
- `systemctl reboot` x2: SSH back in 46 s both times, **no fastboot landing** (devinfo slot b: successful, retry 0;
  boot-success "already marked"). Earlier landings were with push/`reboot-to` or older states; watch it in S7.
- Boot f31631bc: stack active at 16.7 s with nothing by hand, TPU `suspended`/pd_tpu `off-0`; self-test 10/10.
- Boot 9156a61e (`pkgboot.sh`): detector start 1 s, 300/300 identical (mean 12.86 ms), restart 300/300 (12.85 ms),
  0 IOMMU faults, 0 oops; with the detector idle the TPU is suspended and pd_tpu off.

**Rules learned (S2).**
- Never run `pacman -Q` on this phone (it waits at the unknown-key prompt; it cost a 10-min hang again). Read
  `/var/lib/pacman/local`.
- The chain's `pkill -f power-service` / `vendor.google.edgetpu` kill any process whose command line holds those
  strings, an ssh shell running a script that mentions them included (exit 255 mid-start). Keep such strings out of
  commands that start the stack; S4: make the chain's kills exact (pidfiles or `pkill -x`).

### Next steps (S2)

1. S4 (stock parts unmodified, no bring-up code): power HAL IStats patch, VII setup rewrite parameter, verbose kernel
   prints, SELinux in omamobile.config, the K1-era reporter and its units, exact kills in the chain, the chain's fixed
   sleeps (wait for each service's registration instead).
2. Install device-cheetah 0.1.62 on the phone when a build with the staged boot files is at hand.
3. Then S5 (suspend), S3, S6, S7 per TPU-PLAN.md "Goal".

## Previous state (2026-12-03, S1): the TPU powers on demand, like stock; Coral self-test; no tpu-hold

Kernel `omamobile-tpu-20261202` (base kernel-2026.11.24, uncommitted), omamobile-tpu 0.1.20, boot 9dc4776e.

**Why a second power-up wedged the TPU (K1).** pd_tpu (the BLK_TPU power domain, now a genpd through
`exynos-pm-domains`) loses the block's state when it goes off, and stock restores it after every
power-on: CAL's `blkpwr_tpu` save list (CMU_TPU muxes, dividers, PLL_CON3 with its lock wait, QCH,
CONTROLLER_OPTION; SYSREG_TPU 0x104/0x108) and, through pKVM, the TPU's S2MPU (0x1cc60000), which comes
back enabled with every permission clear. Without pKVM, the first DMA after a cycle faulted (SysMMU VID 1)
or the core failed to power on and the firmware crashed. janeiro now saves those registers on the domain's
`GENPD_NOTIFY_PRE_OFF` and writes them back on `GENPD_NOTIFY_ON`, in CAL's order, S2MPU CTRL0 last,
then invalidates the S2MPU and sets the shareability again (DT: `cmu` and `s2mpu` reg entries).

**Like stock's timed wakelock.** The runtime drops its wakelock after every request, so each detector
frame powered the block up and down (72 ms a request). `edgetpu-run.c`'s server now holds a wakelock on
a second client fd while requests come and releases it after `TPU_IDLE_MS` (1000) of idle, as
libedgetpu_util's TimedWakeLockManager does: warm requests 11.7-13.2 ms median, first after idle 73-88 ms,
TPU off when idle.

**Fixed on the way.** `kci_send` (bring-up debugfs) and `statusregs` touched the block while it was off
and aborted the SoC (synchronous external abort in `edgetpu_kci_push_cmd`); they now act only while a
client holds it powered (`-EAGAIN` otherwise). Three warnings on 7.3: `iommu_set_fault_handler` on reused
pooled domains and on the DMA default domain, and `IRQF_ONESHOT` without a thread.

**Results** (logs in `logs/tpu/claude-20261203-s1/`):
- Coral self-test (`omamobile-tpu-selftest`): pass on every boot; 0.788 Scarlet Macaw, 2.4-2.8 ms.
- Cold power cycles, one process each, TPU off before and after: 50 bird + 50 detect (1000 inferences, 0
  unstable outputs), then 30 + 30 with the idle hold, then 50 on the final kernel: all pass.
- Detector service without tpu-hold: 180/180 in six bursts with 8 s idle gaps, three times.
- Kernel log on the final boot: 0 WARNING, 0 oops, 0 page faults. checkpatch --strict: clean but for
  "bindings in a separate patch". W=1 drivers/edgetpu: no warnings. dt_binding_check and dtbs_check
  against the three touched bindings: clean.

## Previous state (2026-12-02, D8): round trip 34 ms -> 12 ms; cold boot passes on omamobile-tpu 0.1.19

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
6. Boot-success (every reboot lands in fastboot once), as in D4.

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
