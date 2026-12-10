<!-- SPDX-License-Identifier: MIT -->
# omamobile-tpu

The Pixel 7 Pro's Edge TPU (Janeiro) as an object detector: SSD MobileNet v1's
backbone runs on the TPU through Google's own runtime (in a chroot, as on
stock), its post-processing runs on the CPU, and the result is served over a
small ZMQ protocol that Frigate's `omamobile_tpu` detector talks to. On the
validated setup the TPU's output is identical to the CPU reference on every
frame tested (300 of 300 per boot, four cold boots; device/cheetah/TPU-STATUS.md
D4-D7). Pixel 7 Pro (`cheetah`) only.

Nothing Google's ships here. The chroot is built from the owner's own factory
image by `tools/tpu-provision` (or `tools/phone-provision --tpu`) on the
laptop and copied to the phone; without it every unit below stays inactive.

## Setting it up

On the laptop, with the phone up over USB and on a boot whose TPU stack hasn't
started:

```sh
tools/phone-provision --first-install --nv-backup DIR --tpu coco_ssd.zip FACTORY.zip
# or the TPU part alone:
tools/tpu-provision --factory FACTORY.zip --model-zip coco_ssd.zip [--replace]
```

- `FACTORY.zip`: cheetah's factory image. Only `CP2A.260705.006` is validated,
  and `tpu-provision` refuses any other.
- `coco_ssd.zip`: TensorFlow's public
  `coco_ssd_mobilenet_v1_1.0_quant_2018_06_29.zip` (Apache-2.0). The stripped
  backbone has to match the validated one byte for byte.
- Needs the Android NDK (`NDK=`) and a Python with `ai_edge_litert`,
  `flatbuffers` and `numpy` (`PYTHON=`); see `tools/tpu-provision --help`.
- An existing chroot is replaced only with `--replace` (`--tpu-replace` in
  `phone-provision`) and is kept as `chroot.prev-DATE`.

It writes `/var/lib/omamobile-tpu/chroot`, `/var/lib/omamobile-tpu/models/ssd-post.json`
and `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`.

## Running it

```sh
systemctl start omamobile-tpu-detector      # this boot
systemctl enable --now omamobile-tpu-detector   # every boot (the owner's call)
```

| File | What |
|---|---|
| `omamobile-tpu-stack.service`, `omamobile-tpu-stack` | The modules in the order proven on hardware (Trusty, GSA, janeiro), the vendor services in the chroot, a one-time graph compile (CPU), and `tpu-hold`, which takes **the boot's one TPU power-up** and keeps it. A second power-up in the same boot wedges the power state machine, so this unit is never stopped or restarted mid-boot: reboot instead. It refuses a boot whose power-up is spent and any phone but a Pixel 7 Pro |
| `omamobile-tpu-detector.service`, `omamobile-tpu-sidecar --backend tpu` | Pulls in the stack, starts the inference server in the chroot, and answers detection requests on `ipc:///run/omamobile/tpu-detector.ipc`. Restarting it is safe: the power-up stays with the stack |
| `/usr/lib/omamobile-tpu/frigate/detectors/plugins/omamobile_tpu.py` | Frigate's detector plugin (`type: omamobile_tpu`), for a Frigate set up to load it |
| `omamobile-tpu` (`-status`, `-gate`, `-selftest` units) | Bring-up reports: the device node, firmware and power-up state |

Neither the stack nor the detector is enabled by the package: they load the
TPU's modules and take the power-up. The first start takes about 80 s (the
module order has fixed waits). The TPU itself takes about 4.3 ms per frame; a
request's round trip is about 12 ms (pipes and copies to the server, post-processing, ZMQ), with the
detector on the mid and big cores (`CPUAffinity=4-7` in its unit; on the little cores it was 34 ms).

## Tests

`test/all` (also run by `tests/packages`): the shell and Python checks. The
Python suites need `numpy`, `pyzmq` and `pydantic` and are skipped, with a
note, where those are missing.
