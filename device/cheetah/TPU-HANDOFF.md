<!-- SPDX-License-Identifier: MIT -->
# Edge TPU handoff

**Current to-do: [TPU-FINISH-PLAN.md](TPU-FINISH-PLAN.md) (2026-12-04).** Read [TPU-STATUS.md](TPU-STATUS.md) first. **Newest (2026-12-04): CP4A amended into PR #1 (`37f1c9b3`) and a wipe-and-install from the CP4A zip passed (TPU-STATUS "CP4A install test"); the phone is a fresh install, not the owner's daily setup.** **Goal (owner, 2026-12-02): like-stock (TPU-PLAN.md "Goal", gates
S1-S7), working 100 %, then a clean PR into main.** Order: S1, S2, S4, S5, S3, S6, S7, PR.
**S1-S7 pass. PR cleanup done 2026-12-03 and S7's boot check re-run on the final build (pass).** Kernel series split done and phone-tested (TPU-STATUS "Kernel series"). Then the omamobile PR (TPU files only; list in TPU-STATUS "PR cleanup"). Nothing is committed: the owner said not yet. Evidence: `logs/tpu/claude-20261203-cleanup/`, `claude-20261203-s7/`, `claude-20261203-s6/`. Bring-up tools: `logs/tpu/bringup-archive-20261203/`. Older: [TPU-ARCHIVE.md](TPU-ARCHIVE.md).

## Upstream-readiness pass (owner, 2026-12-04): review both GitHub PRs, fix everything, match main's style

Owner rules: no non-TPU changes; nothing about testing against stock Android anywhere; CP4A TPU default, CP2A selectable.
Worktree: /tmp/claude-1000/s/510200403983/scratchpad/tpu-pr (omamobile PR #1, branch cheetah-tpu-stack); kernel PR
robertzas/linux-omamobile#1 = ~/omamobile-kernel/wt-tpu-series (branch omamobile-tpu-series, head 92434b6d8).
Reviewer findings (omamobile): blocking 1 --status prints serial digest (install-guided:501 loop over STEPS includes
phone); 2 chroot binds host /dev,/sys, binderfs on host /dev/binderfs (Waydroid conflict), chmods host nodes, no unmount
-> private mount ns like omamobile-fp-chroot (tmpfs /dev, own binderfs, ro sysfs), clients must enter that ns;
3 docs say uid 1000, nothing runs as 1000; 4 hang marker for boot module loads (omamobile-aoc-start model),
TimeoutStartSec=300; 5 android-log-stderr __android_log_assert must abort; 6 LICENSE + SPDX tpu-exec.py;
7 kernel PR must target derekross/linux-omamobile, merge order (blacklist before kernel builds janeiro);
8 CP builds (done in code: tpu-compile table via dladdr, tpu-provision VALIDATED array, install-guided TPU_BUILDS + "here");
9 PR body template checklist + phone-smoke report. Non-blocking: stale refs (phone-provision->tpu-provision, tools/edgetpu-run.c
->bionic/, selftest names, TpuDetectionBackend), K1/frigate test greps, -a14/-iova names, README requirements/removal,
TPU-PLAN status line + runbook, AGENTS rows, DEVICES row, README.md package list, CONTRIBUTING §7, INSTALL.md step,
tpu_zip recheck on resume, procps-ng dep, run.py order, tpu-exec killpg, /tmp logs, tpu-provision test, extractor test.
Style vs main (gnss/fingerprint): LICENSE, root .gitignore, vendor/systemd/system + vendor/udev/rules.d layout,
install header + abs DESTDIR check + LICENSE/version install, PKGBUILD url derekross/omamobile + "Omamobile ..." pkgdesc,
unit Description "Omamobile ...", python libs under /usr/lib/omamobile-tpu (not site-packages).
Also: remove keys/out symlinks; factory-index untested for CP4A; rebase on origin/main (fec36991).

### Pushed 2026-12-04 14:02Z (owner's go; PRs stay on robertzas)
- robertzas/omarchy-mobile#1 force-pushed to d8a89ef4 (on origin/main fec36991), title 0.1.30, body = CONTRIBUTING template.
- robertzas/linux-omamobile#1 (branch omamobile-tpu) force-pushed to aea88bc39 (17 signed-off commits); body: "like stock"
  dropped, review-fix testing added. Kernel PR is NOT moved to derekross (owner: keep both on his GitHub).
- Left: kernel release/publishing omamobile-tpu (upstream steps), reviewer non-blocking items, restore daily phone setup if asked.

### Progress 2026-12-04 06:40 MST (after the 01:33 save below)
- Phone (owner, 2026-12-04): charge limit 50 % (charger `charge_control_end_threshold` 50/45 via the local
  `local-charge-limit.service`, kernel g4be5b76342c9 = wt-tpu-series-test: series + 4 max77759 commits). This kernel
  can't force-discharge (no charge_behaviour, input_current_limit read-only), so it holds at 91 % on the cable.
  Sleep off for always-on USB: `systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
  suspend-then-hibernate.target` (undo: unmask), omamobile-sleep toggle already off.
- Kernel review findings B1-B5 are fixed in wt-tpu-series (aea88bc39, 17 signed-off commits; B1 tested with
  ~/omamobile-kernel/tpu-fault-test, logs/tpu/claude-20261204-fault/). kernel-2026.11.24 still the newest tag;
  derekross omamobile tip 9920f0774. Gate: only the known W=1 artifact (edgetpu-mobile-platform.c built alone).
  NOT pushed: robertzas/linux-omamobile#1 still at 92434b6d8.
- (b) CP2A round trip done on the phone: tpu-provision --replace CP2A -> self-test ok with a fresh CP2A compile;
  back to CP4A (firmware 38cd904a) -> self-test ok, graph bit-identical to the earlier CP4A one. Note: -o on /tmp
  (tmpfs, 5 G free) fails CP4A's system.img extraction ("Can't read a block bitmap"); use the default out/.
- (d) omamobile PR squashed locally: d8a89ef4 on cheetah-tpu-stack (backup branch cheetah-tpu-stack-presquash-20261204),
  one "Stock clients" comment reworded in tpu-server.c. pr-check, tests/install-guided, package tests pass; tests/all
  owl conformance + shell/owl-widgets/omarchy package tests fail identically on origin/main (env). PR body ready at
  /tmp/claude-1000/s/091054524699/scratchpad/pr1-body.md (smoke from clean boot 22ea79b6). NOT pushed.
- Reboot landed in fastboot once again (slot B retry 1): boot-success refuses devinfo 3.19 (CP4A bootloader);
  the 3.19 fix is uncommitted non-TPU work in the rebase worktree's omamobile-bootctl.c. fastboot reboot booted B.
- Waiting on the owner: go to force-push both (omamobile PR #1 with lease + body; kernel PR #1 to aea88bc39),
  and whether the kernel PR moves to derekross/linux-omamobile.

### Progress at context save (2026-12-04 01:33Z)
Local commits on cheetah-tpu-stack in the PR worktree (NOT pushed; rebased on origin/main fec36991):
6fded531 (old PR commit) + WIP 2ef6d52b (CP2A/CP4A) + WIP "upstream-readiness pass". Squash all three into one commit
before pushing (message: omamobile-tpu 0.1.30, device-cheetah 0.1.62: the Pixel 7 Pro's Edge TPU), force-push with lease,
then update the PR body to CONTRIBUTING §6.5's template (checklist + tools/phone-smoke report).
Done: blocking 1 (--status skips phone, test added), 2 (lib/omamobile-tpu-chroot: unshare private ns, tmpfs /dev with
mknod'ed janeiro/dma_heap 0660 root:1000, own binderfs, ro /sys; lib/omamobile-tpu-exec joins ns via sm.pid, modes
daemon/run/serve; spawn.py removed), 3 (sm, server, compiler run as uid 1000), 4 (marker /var/lib/omamobile/tpu-bringup-started,
start --retry, die removes it), 5 (log shim aborts via tgkill), 6 (LICENSE, SPDX check in test/all), 8 (tpu-compile.c table via
dladdr; tpu-provision VALIDATED array + phone checks before extraction; install-guided TPU_BUILDS + "here" answer, tpu_sha256
recheck on resume; device.conf TPU_BUILDS; factory-index untested CP4A). Layout like gnss/fingerprint (vendor/, lib/, .gitignore,
install style, PKGBUILD url/desc, python under /usr/lib/omamobile-tpu, programs renamed tpu-server/tpu-compile, source tpu-server.c).
Docs: package README rewritten, TPU-PLAN rewritten (no stock testing, runbook), INSTALL-GUIDED rows, AGENTS row + gotcha,
README.md, DEVICES.md row, CONTRIBUTING §7, INSTALL.md step, device-cheetah README row. omamobile-tpu 0.1.30.
Tests: package test/all, device-cheetah, install-guided (54 ok), make-bundle, tools-help, chroot-extractors, phone-provision,
factory-index, grep-q/head-pipes, pr-check all pass (install-guided re-run needed after last test edit? it passed at 54 ok).
Phone (boot 6e6430ce, series kernel g18eefd2dfc46, omamobile-tpu 0.1.30 installed with
pacman --config /tmp/pacman-noomamobile.conf -U, after removing the .sig): stack up at boot, sm as uid 1000, 0 host mounts,
host nodes untouched, selftest ok (1058 us). Was running: 30 power cycles + 4 parallel x200 (${S}/fx.sh, graph in
chroot/data/omamobile-tpu/selftest/*.dgc0, input parrot-224.rgb) - re-run to confirm.
Phone result 01:33Z: 30/30 power cycles same output, 4 parallel x200 all ok (uid 1000, private ns). Still to do: (a) done; (b) test CP2A: tools/tpu-provision --replace --factory
~/.cache/omamobile-install/factory/cheetah-cp2a.260705.006-factory-23d564ad.zip, restart stack, selftest, then back to CP4A;
(c) kernel PR review DONE, findings in /home/robertzas/projects/omarchy-mobile/logs/tpu/claude-20261204-review/kernel-pr-review.md (blocking: SysMMU port panics on every TPU fault (report_iommu_fault path dropped), genpd notifier never removed (UAF after unbind), iommu_paging_domain_alloc ERR_PTR checked as NULL + JANEIRO depends on SAMSUNG_IOMMU, "stock" wording in 5 commit messages + comments + PR body, 354c7c245 Tested paragraph copied from 04e5ea6b6; base kernel-2026.11.24 still newest tag, cherry-picks cleanly onto origin/omamobile tip 9920f0774). Fix these in ~/omamobile-kernel/wt-tpu-series (rebase -i not available: use fixup commits + GIT_SEQUENCE_EDITOR, owner signs off again), then (no stock-testing mentions in commit
messages), check newest kernel tag; ask owner before opening anything against derekross upstream; (d) squash+push omamobile PR,
update its body; (e) restore owner's daily phone setup only if asked (camera not now).
Reviewer non-blocking items left: tpu-provision test file, extractor profile test, cache growth note.

Operating rules: AGENTS.md §1 (identity gate before every phone write; the standing authorization covers
non-bricking reboots/pushes on this cheetah; announce reboots: the phone is shared). Working folder is this
worktree (`~/projects/omarchy-mobile-rebase`); logs/keys/out live in `~/projects/omarchy-mobile`.
Owner rule: no non-TPU changes (SELinux stays as upstream). Kernel worktree: `~/omamobile-kernel/wt-tpu-20261202` (branch `omamobile-tpu-20261202`, base kernel-2026.11.24,
edits uncommitted), output `~/omamobile-kernel/out-tpu-20261202`. Build with `WORK=~/omamobile-kernel`.
Slot B images before this kernel: `~/omamobile-kernel/slotb-backup-20261203-s4-gddf80699/` (S4 build, with modules).

Phone at handoff (2026-12-03, after cleanup): boot 1e312eef, kernel S6 build (`…-gddf80699f98b-dirty`), `omamobile-tpu` 0.1.26, chroot = the trimmed tpu-provision tree (`out/tpu-provision-clean`, 105 files), S7 scripts in `/root/s7`, test models in `/root/s3models`; device-cheetah 0.1.61 (old masked TPU unit, inert).
Reboot with `systemctl reboot` (no fastboot landing in S2). If it lands in fastboot: `getvar product` must say
`cheetah` and the serial must equal `FASTBOOT_SERIAL` in the gitignored `omamobile.local.conf` (never print it); then
`fastboot -s "$FASTBOOT_SERIAL" reboot`. Cold-boot detector test: `sh /root/pkgboot.sh /root/OUT.txt`.
Build on the phone: copy `packages/omamobile-tpu` to `/home/robertzas/build-s2`, `runuser -u robertzas -- makepkg -f
--nodeps`, then `pacman --config /tmp/pacman-noomamobile.conf -U` (recreate that file after a reboot: awk without the
`[omamobile]` section). **Never `pacman -Q`** (key prompt hangs). (The chain no longer uses `pkill`: kills are by pidfile.)
