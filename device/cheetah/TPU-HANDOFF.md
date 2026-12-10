<!-- SPDX-License-Identifier: MIT -->
# Edge TPU handoff

Read [TPU-STATUS.md](TPU-STATUS.md) first. **"Current state" is D8 (2026-12-02): round trip 34 -> 12 ms
(`CPUAffinity=4-7` on the detector, block NMS in `ssd.py`, bit-exact), `omamobile-tpu` 0.1.19, a cold boot
passes (300/300).** D7 added `tools/phone-provision --tpu`, the package README and tests. Nothing is
committed: the owner said not yet. Resume from "Next steps (D8)". **Goal (owner, 2026-12-02): like-stock (TPU-PLAN.md "Goal", gates S1-S7), working 100 %, then a clean PR into main; S1 first.** Evidence:
`logs/tpu/claude-20261202-sysmmu/d8/`, `d7/`, `d6/`, `d5/`. Earlier handoffs: [TPU-ARCHIVE.md](TPU-ARCHIVE.md).

Operating rules: AGENTS.md §1 (identity gate before every phone write; the standing
authorization covers non-bricking reboots/pushes on this cheetah). One TPU power-up per boot (K1):
`tpu-hold` (in `omamobile-tpu-stack.service`) holds it; never stop the stack unit or kill tpu-hold
mid-boot (restarting the detector is fine). `tpu-provision` refuses a boot whose stack has started: reboot first.
Kernel worktree: `~/omamobile-kernel/wt-tpu-20261202` (branch `omamobile-tpu-20261202`, base
kernel-2026.11.24), output `~/omamobile-kernel/out-tpu-20261202`. Build with `WORK=~/omamobile-kernel`.
Slot B images before this kernel: `~/omamobile-kernel/slotb-backup-20261202-g22583842/`.

Phone at handoff (2026-12-02): boot a346eee8, `omamobile-tpu` 0.1.19, stack + detector running (started
by hand, not enabled); provisioned chroot in place; `omamobile-modem` skipped by its latch since 11-28. Reboots land in fastboot once: `fastboot devices` must
list the serial pinned in the gitignored `omamobile.local.conf` (`FASTBOOT_SERIAL`) and `getvar product`
must say `cheetah`; then `fastboot -s "$FASTBOOT_SERIAL" reboot`. Cold-boot test: `sh /root/pkgboot.sh
/root/OUT.txt`. pacman on the phone: `--config /tmp/pacman-noomamobile.conf` (`[omamobile]` section removed
from `/etc/pacman.conf` with awk; recreate after a reboot), build with `makepkg -f --nodeps` as the user.
