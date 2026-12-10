# TPU stock oracle: capturing the setup the firmware wants

Status: **attempted 2026-11-14, partial (U400).** The owner approved the
userdata loss. Stock Android 17 booted on slot A after the factory reset, and
the capture ran, but a `user` build denies adb root, dmesg and vendor files, so
the VII bytes are not in it. The private capture is
`~/omamobile-backups/tpu-stock-20261114`. The Arch root was reinstalled from the
p0a image and the TPU transport came up with the CP3A firmware (U401/U402).
This runbook stays for a debuggable stock or a second phone; the live producer
route is now the stock HAL in the vendor chroot (TPU-PLAN §15.4).

## Why this exists

On our A17 firmware the VII door is gated by `Setup is not done yet`, KCI 15/16
refuse host calls (U380), and no public source contains a setup producer (U367).
The only place the setup has ever run is stock Android on slot A. This runbook
captures it: the VII elements stock's HAL submits, in order, with their exact
bytes and their answers. That capture is the input the plan's G0 gate needs.

## The risk, stated before anything else

Stock Android on slot A boots with its own `userdata` expectations. Ours holds
the Arch root. Stock cannot decrypt it and **may format it**, exactly as on the
tegu precedent in AGENTS.md. Choose one before starting:

- **accept the loss** of the installed Arch root (reinstall from a release
  bundle afterwards), or
- **use a second phone**, or
- **stop here**. No step below is required for anything else in the plan.

Record the choice, with its date, in this file. An agent may not make it.

## Prerequisites (read-only, all must pass)

1. `tools/phone-smoke` on the running Arch phone: storage guard, root, session,
   USB, display, battery.
2. `tools/nv-backup` of `efs`, `efs_backup`, `modem_userdata`, `persist`,
   `modem_a/b`, then `--check` against it. Store it off-repo; it holds the IMEI.
3. A recovery artifact for the Arch root. Checked 2026-11-14: the local rootfs
   image exists and is intact - `out/cheetah/omamobile-rootfs-cheetah-2026.11.13-tpu3-aarch64.img.zst`
   (2.9 GB; sha256 `4b0542e1…` checked, U395), built from the current pins with the current
   `out-tpu` modules. No signed bundle is built yet (`out/repo` is empty), so a
   release reinstall needs `tools/release` first; the image is the recovery
   artifact this runbook relies on.
4. `tools/phone-ssh 'cat /proc/cmdline'` and the slot (`omamobile-bootctl slot`
   or `/proc/cmdline`'s `androidboot.slot_suffix`), recorded here.

**Stop** if any prerequisite fails. There is nothing to recover with afterwards.

## Steps

### S1 (owner, risk high). Boot stock on slot A

**The buttons, not `bin/omamobile fastboot`:** that helper cannot reach fastboot
on this ABL - `reboot-to bootloader` is ignored and its sysrq-c fallback only
warm-reboots into slot B (U385). So: with the phone off or on, hold **Volume
Down, then Power**, about 20 s, until the bootloader screen. Then:

    fastboot devices
    fastboot getvar current-slot          # expect b
    fastboot getvar slot-successful:b     # expect yes
    fastboot --set-active=a
    fastboot reboot

Record each output here before continuing. **Expect stock recovery**, not
Android: our Arch root on `userdata` is not an Android data partition, so stock
offers "Try again" / "Factory data reset" (U396). **Pass:** with the accepted
risk, choose **Factory data reset**, stock boots, and the TPU node exists
(`/dev/janeiro` or the vendor HAL's device) under `adb shell`. **Stop:** if the
loss is not acceptable after all, hold Volume Down + Power for fastboot, set
slot B active again, and stop the run. **Rollback:** `fastboot --set-active=b`
and boot Arch; after the wipe Arch is gone, so the return is
`tools/install-phone` from `...tpu3...` (its `--verify-only` passes, U396).

### S2 (owner, risk medium). Capture the setup sequence

Run `tools/tpu-stock-capture` (NNAPI before/after) with the phone idle, then once
with a model actually compiled for the TPU. Expect `logcat` lines naming
`edgetpu_app_service`, `vii`, and `Setup`. **Pass:** the capture holds the setup
elements with their bytes and replies. **Stop:** if the HAL never loads, capture
`logcat -b all` for 60 s and stop; a missing HAL is a finding, not a failure to
push through.

### S3 (owner, risk medium). Return to Arch

`fastboot --set-active=b`, boot, then `tools/nv-backup --check` again (stock has
written `efs`, `persist`, `modem_userdata`; a mismatch is expected and is why a
fresh backup follows) and take a new one.

## What the capture must contain to count

- the VII element bytes for the first setup submission, and its reply;
- the order of any follow-up elements;
- the firmware build id stock loaded (differs from ours or not);
- whether the gate line `Setup is not done yet` appears at all on stock.

If the gate appears on stock too, the falsifier in TPU-PLAN §13 fires: the gate
is not about the HAL, and the whole route needs re-reading.

## AGENTS.md rules that also bind this runbook

- **Stop the modem before every reboot here.** `systemctl stop omamobile-modem`
  first (a `reboot-to` or a raw reboot skips its clean stop and spends the one
  unclean end the guard allows). This applies to S1 and S3.
- **Announce S1 to anyone holding the phone**: it takes the screen, then boots a
  different OS, and the Arch session is gone until S3.
- **Only slot flags and stock's own recovery writes happen here.** No `fastboot
  flash`, no `devinfo`, no `vbmeta`, nothing under `/dev/sd*`; the storage guard
  runs in Arch and does not protect anything stock does.
- **Pixel 7 Pro AVB footers:** slot B's images must keep their footers. If stock
  falls back to recovery, choose neither "Try again" nor "Factory data reset":
  hold Volume Down + Power for fastboot and set slot B active.
- **Take a fresh read-only NV backup after S1** (stock rewrites `efs`, `persist`
  and `modem_userdata`), then re-check it before any modem work.
- **If USB does not come back after a replug**, `omamobile-usb-rescue` closes the
  data switch while VBUS is valid; do not assume the phone is off the bus for good.

## Decision record

    date: 2026-11-14
    chosen: accept the loss of the Arch userdata
    who: the owner, through the Freebuff session's G0 question
    next read-only backup taken: ~/omamobile-backups/nv/cheetah-tpu-g0-20261114
    (tools/nv-backup; --check reports all 7 partitions SAME)
    run result 2026-11-14: S1 ran; stock Android 17 booted after Factory data
    reset; S2 captured /dev/edgetpu, /dev/edgetpu-soc and the Darwinn/Edgetpu
    HAL services but no VII bytes (user build: adb root, dmesg and vendor files
    denied); S3 returned through the p0a reinstall; fresh NV backup
    ~/omamobile-backups/nv/cheetah-tpu-g0-return-20261114 (all 7 SAME).

## What to capture, now that the firmware side is mapped (2026-11-15)

The oracle's job is narrow: record the **first VII command a stock kernel
delivers to the firmware after the image is loaded**, before the delegate's
sync, with the element's 48 bytes and the payload bytes. That command is the
producer the gate is waiting for.

1. On a debuggable stock build (or a second phone), trace the driver's VII
   submission path for one cold boot: the element's 12 words (`seq`, `code`,
   `+10`, `+12`, iova, size, …) and the payload at the iova. `bin/omamobile
   capture` already pulls stock dmesg; add a kprobe on the function that rings
   the VII doorbell, or an `LD_PRELOAD` on the HAL's `ioctl` in the vendor
   chroot (the HAL is 33 MB and its `Hal::Create` is the shortest path).
2. Record whether that command's `code` is the element's `+8` u16, and whether
   `+12` is the 0x35614856 word the one earlier capture showed. Those two
   fields are the only ones the AP has never varied correctly (U467).
3. Capture the reply: `code` and `retval` from
   `struct edgetpu_vii_response_element` (word2's low 16 bits, words 4-5).
4. If the capture needs a stock boot, it needs slot A and the owner's explicit
   go, a fresh NV backup afterwards (stock rewrites `efs`, `persist`,
   `modem_userdata`), and no `--set-active` on the 7 Pro without the runbook.
