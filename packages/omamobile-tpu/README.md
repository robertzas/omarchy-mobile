<!-- SPDX-License-Identifier: MIT -->
# omamobile-tpu

The Pixel 7 Pro's Edge TPU (Janeiro) as an OS capability: the kernel driver
powers the TPU on demand, the stack Google's runtime needs starts at boot, and
three commands compile a model, run it, and check the TPU. What runs on it is
the user's business: this package ships no model, library or service that uses
the TPU. Pixel 7 Pro (`cheetah`) only.

Nothing Google's ships here. Google's TPU runtime and compiler are bionic
programs, so they run in a chroot built from the owner's own factory image by
`tools/tpu-provision` (or `tools/phone-provision --tpu`) on the laptop and
copied to the phone; without it the stack stays inactive.

## Setting it up

On the laptop, with the phone up over USB:

```sh
tools/phone-provision --first-install --nv-backup DIR --tpu FACTORY.zip
# or the TPU part alone:
tools/tpu-provision --factory FACTORY.zip [--replace]
```

- `FACTORY.zip`: cheetah's factory image. Only `CP2A.260705.006` is validated,
  and `tpu-provision` refuses any other.
- Needs the Android NDK (`NDK=`); see `tools/tpu-provision --help`.
- An existing chroot is replaced only with `--replace` (`--tpu-replace` in
  `phone-provision`) and is kept as `chroot.prev-DATE`. While the stack runs,
  the new tree waits in `chroot.new` and the stack puts it in place at the
  next boot, before it mounts `/dev`, `/sys` and `/proc` into it. Remove an
  old `chroot.prev-*` with `rm -rf --one-file-system`.
- When the stack is not running, the tree goes in place at once and the stack
  is started; it starts at every boot from then on.

It writes `/var/lib/omamobile-tpu/chroot` and
`/usr/lib/firmware/updates/google/edgetpu-janeiro.fw`.

## Using the TPU

```sh
omamobile-tpu-compile model.tflite            # prints the compiled graph's path
omamobile-tpu-run model.tflite input.bin -o out/   # out/output0.bin, ...
omamobile-tpu-run model.tflite input.bin --repeat 100 --json
```

- **Models:** a quantized (uint8/int8) TFLite model that the TPU can run
  whole. Google's compiler (`libedgetpu_tflite_compiler`, on the CPU) turns
  it into a graph for this TPU; `omamobile-tpu-run` compiles a `.tflite` on
  first use and keeps the graph (keyed by the model's SHA-256) in the chroot's
  `/data/omamobile-tpu/cache`. A model with an op the TPU lacks is refused
  with the compiler's diagnosis, for example SSD's
  `TFLite_Detection_PostProcess` custom op: cut the model before that op and
  run the rest on the CPU. Models compiled by Coral's `edgetpu_compiler`
  (`*_edgetpu.tflite`) are for a different TPU: give the quantized model they
  came from.
- **Tensors:** the input is the input tensor's raw bytes (`-` reads standard
  input); each output tensor is written as raw bytes. One input tensor.
- **Several at once:** any number of runs, of the same or different models,
  share the TPU; the driver schedules them.
- **Power:** the TPU is off until a request comes and goes off again a second
  after the last one (as stock's timed wakelock does); the first request after
  an idle gap pays the power-up, about 70 ms. Suspend works with the stack up.
- **Clock:** each request carries the runtime's power state, from which the
  TPU firmware sets the clock: `--power max` (the default, 1066 MHz, the
  TPU's nominal and highest clock), `medium`, `low` (712 MHz) or `min`
  (226 MHz, what a request without a power state gets). The thermal policy
  lowers the clock when the TPU's zone runs hot.
- **Root:** Google's runtime runs in the chroot, so these commands run as
  root. The device node itself is `/dev/janeiro`, mode 0660, group `render`
  (udev rule), as stock's ueventd sets it for one group.

### For your own client

`omamobile-tpu-run` is a thin wrapper. The program that runs a graph is
`/vendor/bin/edgetpu-run-iova GRAPH` in the chroot (`tools/edgetpu-run.c`), with
`TPU_POWER_STATE` (3 min, 5 low, 6 medium, 7 max, the default) and `TPU_IDLE_MS`
(how long the TPU stays powered after a request, default 1000; see
`omamobile_tpu/tpu.py` for the environment and the launcher). It talks on fd 3
(requests) and fd 4 (replies), little-endian:

```
hello    "TPUS" u32 version(1) u32 input_bytes u32 n_outputs u32 output_bytes[n_outputs]
request  "TREQ" u64 seq u32 length, then the input bytes
reply    "TRSP" u64 seq i32 status u32 device_us, then (status 0) every output tensor in order
```

A failed request ends the server after its reply; EOF on fd 3 ends it cleanly.

## The stack

| File | What |
|---|---|
| `omamobile-tpu-stack.service`, `omamobile-tpu-stack` | Starts at every boot (a vendor wants link; `systemctl mask omamobile-tpu-stack` keeps it off), once the chroot is provisioned: Trusty, GSA and janeiro, each awaited until it is ready, and the vendor service manager in the chroot, the one Android service the TPU runtime uses (libedgetpu_util looks up its stats service there and waits for ever without one; Google's binary, unpatched, with a SELinux-call shim and a log shim). It refuses any phone but a Pixel 7 Pro, and a kernel whose TPU node has no power domain. `omamobile-tpu-stack status` is read-only |
| `70-omamobile-tpu.rules` | `/dev/janeiro`: group `render`, 0660 |
| `omamobile-tpu-compile`, `omamobile-tpu-run` | Compile a model, run a model or graph (above) |
| `omamobile-tpu-classify GRAPH INPUT` | Runs a compiled classifier on one raw frame and checks its answer (`--labels`, `--expect`, `--min-score`, `--reference`, `--tolerance`, `--repeat`, `--interval`, `--json`); the self-test uses it |
| `omamobile-tpu-selftest` | The public check below |

The stack is up about 5 s after power-on.

## Checking the TPU (anyone can repeat this)

```sh
omamobile-tpu-selftest            # --repeat N, --json
```

It runs Coral's public MobileNet v2 iNaturalist bird classifier on its test
picture of a scarlet macaw ([google-coral/test_data](https://github.com/google-coral/test_data),
Apache-2.0). The model, labels and picture come from a pinned commit and are
checked against their SHA-256 (the first run needs the network; or copy the three
files into `/var/lib/omamobile-tpu/chroot/data/omamobile-tpu/selftest/`). The
model is compiled on the phone like any other and the picture is resized with
Pillow. Pass: the top-1 class is `Ara macao (Scarlet Macaw)` at 0.7 or more on
every run, and every run gives the same output. On the reference phone: 0.788
(LiteRT on the CPU: 0.797; the TPU and the CPU kernels round up to 3
quantization steps apart), 2.4-2.8 ms per frame on the TPU. A pass is recorded
in `/var/lib/omamobile/tpu-setup-proven`.

## Tests

`test/all` (also run by `tests/packages`): the shell and Python checks. The
Python suites need `numpy` and are skipped, with a note, where it is missing.
