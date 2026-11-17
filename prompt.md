# Edge TPU bring-up handoff: cheetah (Pixel 7 Pro, gs201)

**2026-11-16, rev 108.** Read `AGENTS.md`, then `device/cheetah/TPU-PLAN.md`
(plan of record). Live status: `device/cheetah/TPU-STATUS.md` (newest first).
Evidence: `device/cheetah/TPU-HISTORY.md` (newest-first U-log; U545-U548 are
this session's).

**The setup completed once (18:15) and has been refused since 18:33.** Same
payload, same firmware, same layout: status 9 and the firmware logs
`Setup is not done yet received a command of type 0`, while the driver's own
dump shows the correct 128 bytes in the mapped page. The blob, the mapping
layout and order, the sync, the write timing and the module build are all ruled
out. The remaining suspect is the **device-side translation** (which
domain/page table a host mapping is programmed into, and which context the
firmware's mailbox reads through). **No model has run; no inference is
claimed.**

## 1. The state in one screen

| Works | Evidence |
| --- | --- |
| Power-up, GSA firmware load (CP3A `7ea9100f…`, version 925724637), KCI 11/2/5 | dmesg after the first opener |
| KCI OPEN_DEVICE/CLOSE_DEVICE/GET_USAGE (9/10/21), VII create/finalize | dmesg |
| Buffer map, sync (at a mapping **start**), element submit, response ring | `tpu-vii` runs |
| The gate dispatches field 1 = 5 to the setup handler `0x100b2a20` | disassembly, U533 |
| **The setup completed once** with a 16 MiB scratch at `0xfe000000` | rev 107, U538 |
| A 4 KiB host page can be the element's payload address | U539 run |

| Does not work | Evidence |
| --- | --- |
| The setup now, from any layout tried | U547, U548 |
| A second power-up in one boot | U546 |
| A payload address inside the scratch | U548 (reads `0xff`) |
| A model load or an invoke | nothing sent yet |
| Repeating an element without a fresh `seq` | U536 |

## 2. What was ruled out for the regression (do not repeat it)

One reboot per row; all return setup status 9 with the firmware logging type 0
unless noted.

| Variant | Outcome |
| --- | --- |
| Rev 107's exact layout: 4 KiB at `0xfffff000`, scratch 16 MiB at `0xfe000000`, payload `setup-fe-16m.bin` | 9 |
| Plus an 8 MiB blob mapping at `0xfd800000` | 9 |
| Setup on its own page after the blob (`0xfd7ff000`) | 9 |
| Setup page mapped **before** the scratch (`0xffffe000`) | 9 |
| `sync_buffer` on the setup page before the submit (returns 0) | 9 |
| Fill the page before the 16 MiB scratch is created and zeroed | 9 |
| Installed `janeiro.ko` vs the preserved `/root/janeiro.ko.orig` | identical |
| Setup copied **into** the scratch at `+0xf00000`, submitted from `0xfef00000` | 9, firmware reads **type 255** |

Checks that passed: the payload sha256 (`13c2218d…`) matches on the host and in
the chroot; the firmware sha256 (`7ea9100f…`) is unchanged since 16:20; the
sync at a mapping start returns 0; the driver's dump shows the exact payload
bytes for `0xfffff000`.

Two leads, in order:

1. **The mapping's domain.** `get_iommu_map_params()` resolves the group's
   `context_id` to a domain and `edgetpu_mmu_map()` mirrors the mapping into it
   only when that domain is not the device's default domain. The firmware reads
   through the TPU's sysmmu with the mailbox's context. Instrument
   `edgetpu_mmu_map()` (and `edgetpu_mmu_map_iova_sgt()`): `etdev_info` the
   `context_id`, `params.domain`, whether it equals
   `iommu_get_domain_for_dev(etdev->dev)`, the mirror's `iova`/size, and the
   group's `context_id` at map time.
2. **A live `mappings` dump.** `/sys/kernel/debug/edgetpu/janeiro/mappings`
   prints the KCI context only. With a client holding its fd open
   (`VII_HOLD=30`), read it from a second SSH and confirm whether a VII group
   section appears and which addresses it lists.

Also unresolved: the successful boot's dmesg has **no**
`finalize: detachable 1 wakelock 1 context 1073741824` line, which every boot
since prints. Both modules left on the phone print it, so the build that ran at
18:15 is gone. If the domain hypothesis stalls, restore a module from that
window and compare.

## 3. Two failure modes to tell apart

- Outside the scratch, a host page reads back as **0** (type 0): the firmware
  read *a* page of zeros, not ours.
- Inside the scratch (`0xfef00000`), it reads **0xff** (type 255): a failed
  read returns all-ones.

Use that in every report: type 0 means "mapped, but not our page"; type 255
means "not translated at all".

## 4. Reproducing a run

Build the client on the laptop (AOSP clang from the pinned toolchain):

```sh
CL=~/.cache/omamobile/toolchain/clang-r596125/bin/clang
C=$PWD/out/vendor-chroot-edgetpu/root
$CL --target=aarch64-linux-android30 -O2 -fPIE -pie -nostdlib -fuse-ld=lld \
  -Wl,-e,_start -Wl,-dynamic-linker,/system/bin/linker64 \
  -o out/tpu-client/tpu-vii tools/tpu-vii.c \
  -L$C/apex/com.android.runtime/lib64/bionic -L$C/system/lib64 \
  -L$C/vendor/lib64 -llog -lc
CH=/var/lib/omamobile-tpu/chroot
tools/phone-ssh "cat > $CH/vendor/bin/tpu-vii.new && chmod 755 $CH/vendor/bin/tpu-vii.new && mv $CH/vendor/bin/tpu-vii.new $CH/vendor/bin/tpu-vii" < out/tpu-client/tpu-vii
tools/phone-ssh 'cat > /root/tpu-exec.py.new && chmod 755 /root/tpu-exec.py.new && mv /root/tpu-exec.py.new /root/tpu-exec.py' < tools/tpu-exec.py
```

Boot protocol (one power-up per boot; `systemctl reboot` stops the modem
cleanly, so no separate stop is needed):

```sh
tools/phone-ssh 'systemctl mask omamobile-tpu 2>/dev/null; sync; systemctl reboot'
# wait for a --fresh SSH with uptime < 120 s
tools/phone-ssh 'modprobe janeiro; while [ ! -e /dev/janeiro ]; do sleep 0.3; done; chmod 666 /dev/janeiro'
tools/phone-ssh "for d in dev proc sys; do mountpoint -q $CH/\$d || mount --bind /\$d $CH/\$d; done; ln -sfn janeiro /dev/edgetpu; ln -sfn janeiro $CH/dev/edgetpu; stat -c '%F %t:%T' $CH/dev/janeiro"
```

The chroot node must read `character special file 1f6:0`; a stale node (major
505 vs the live 501/502) makes every ioctl `ENOTTY`.

Run:

```sh
tools/phone-ssh "cd /root; R=$CH TPU_UID=0 TPU_TIMEOUT=200 VII_ADDR=0 \
  VII_BLOB=0 VII_SETUP_DUMMY=1 VII_HOLD=6 \
  timeout 220 /root/tpu-exec.py run /vendor/bin/tpu-vii \
  /vendor/etc/vii/setup-fe-16m.bin /vendor/etc/vii/cmd-t2.bin"
```

Then `dmesg | grep -E "vii-|Powering|vii_handler"`. Unmask the unit when the
session is done: `systemctl unmask omamobile-tpu`.

## 5. `tpu-vii` knobs (all passed through `tpu-exec.py`'s whitelist)

| Variable | Meaning |
| --- | --- |
| `VII_SCRATCH`, `VII_SCADDR` | scratch size (hex) and expected iova |
| `VII_BLOB`, `VII_BADDR` | blob size (hex; `0` = no blob mapping) and expected iova |
| `VII_COPY` | `FILE@OFF[,FILE@OFF…]` copied into the blob before the commands |
| `VII_SETUP_DUMMY=1` | deliver the setup from the first mapped page (`0xfffff000`) |
| `VII_SETUP_FIRST=1` | map the setup's page before the scratch and the blob |
| `VII_SETUP_IN_SCRATCH=0xOFF` | copy the setup into the scratch at `OFF` and submit from there |
| `VII_CODE`, `VII_SETUP_CODE`, `VII_T10` | element code (`0x000b0005`), setup-only code, priority byte (11) |
| `VII_SYNC_SETUP`, `VII_SYNC_MAP` | sync the setup page / every payload page before its submit |
| `VII_HOLD` | seconds to keep the fd open after the last submit (do this on failure) |

A 4 KiB `sync_buffer`/`map_buffer` find their mapping by exact start address;
a sync at an offset inside a larger mapping returns `EINVAL`.

## 6. Do-not-repeat list

- **One power-up per boot.** A failed client spends it; a second open is
  refused (`K1: power-up 2 refused`, `EBUSY`). Reboot instead.
- **The payload dump is exact-match.** `vii-payload …: no mapping` for an
  address inside a larger mapping is expected; a client that exits clears the
  group before the dump runs. Hold the fd.
- **Do not re-burn boots on client layouts** until the driver logs the domain:
  the layout is not the variable (U547).
- **A silent 9 from the publisher was a size (1 MiB), not a schema** — 16 MiB
  at `0xfe000000` is the reference.
- **Do not read `retval` as data** (it is a code address) and **do not trust a
  pre-relocation table slot** (`0x0FF0xxxx` = runtime − `0x100000`).
- **Never claim a model or an inference until one runs.**

## 7. Safety

- Stop the modem before a `push`/`reboot-to`; `systemctl reboot` stops it.
  Announce anything that affects the screen. Slot B is marked: keep resets few.
- Never weaken the storage guard, never write the modem's NV partitions, and
  check `dmesg | grep ufshcd_err_handler` after modem power changes.
- The chroot and firmware are Google's files: keep them local; nothing
  identifying (serial, MAC, IMEI, SSID) goes into the repository or a log
  excerpt.

## 8. Evidence

- `logs/tpu/s3a-u545…u549*.log`: this session's runs (layout, type 0/255,
  module swap).
- `logs/tpu/s3a-types-20261116c.log`: the last accepted setup (18:15).
- `logs/tpu/s3a-dmesg-20261116.log`: that boot's dmesg (no `detachable` line).
- `device/cheetah/TPU-HISTORY.md` U523-U528 (older facts) and U539-U548 (this
  session).
